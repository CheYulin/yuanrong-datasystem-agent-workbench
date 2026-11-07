#!/usr/bin/env node
const assert = require('assert');
const fs = require('fs');
const http = require('http');
const path = require('path');
const crypto = require('crypto');
const playwrightModule = process.env.OVYR_PLAYWRIGHT_MODULE || '/home/t14s/.nvm/versions/node/v22.22.1/lib/node_modules/openclaw/node_modules/playwright-core';
const chromiumExecutable = process.env.OVYR_CHROME_EXECUTABLE || '/home/t14s/.cache/puppeteer/chrome/linux-148.0.7778.97/chrome-linux64/chrome';
const {chromium} = require(playwrightModule);
const options = {};
for (let i = 2; i < process.argv.length; i += 2) options[process.argv[i].replace(/^--/, '')] = process.argv[i + 1];
assert(options.root && options.output, 'usage: --root public-tree --output new-receipt.json [--base-url URL]');
const root = path.resolve(options.root), output = path.resolve(options.output);
assert(!fs.existsSync(output), 'Refuse to overwrite prior browser evidence');
const manifest = JSON.parse(fs.readFileSync(path.join(root, 'package.manifest.json')));
const exported = JSON.parse(fs.readFileSync(path.join(root, 'PUBLIC-EXPORT.json')));
const runIds = exported.sealed_source_validation.run_ids;
const pages = [{kind:'overview', file:'index.html', run:null}];
for (const run of runIds) for (const [kind, suffix] of [['read','bottleneck.local.html'],['write','bottleneck.write.html'],['numa','numa.local.html'],['triage','report.local.html']]) {
  const sources = Object.keys(manifest.files).filter(file => file.startsWith('runs/' + run + '/') && file.endsWith('/' + suffix));
  assert.equal(sources.length, 1, run + ' ' + kind + ' page mapping');
  pages.push({run, kind, file:manifest.files[sources[0]]});
}
let server, browser;
const result = {status:'running', started_at:new Date().toISOString(), source:root, requested_base_url:options['base-url'] || null,
  validator_sha256:crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex'),
  playwright_module:playwrightModule,chromium_executable:chromiumExecutable,
  expected_runs:runIds.length, expected_pages:pages.length, widths:[1440,900,390], checks:[], errors:[]};
const save = () => fs.writeFileSync(output, JSON.stringify(result, null, 2));
async function initializeCharts(page) {
  for (const chart of await page.locator('.chart').all()) if (await chart.isVisible()) await chart.scrollIntoViewIfNeeded();
  await page.waitForTimeout(220);
}
async function registry(page) {
  return page.evaluate(() => {
    const health = ReportRegistry.audit({requireComplete:true,checkLayout:true});
    return {valid:health.valid, revision:health.revision, errors:health.errors,
      states:health.components.map(component => ({id:component.id,state:component.state,reason:component.reason,
        sourceCount:component.sourceCount,matchedCount:component.matchedCount,observedCount:component.observedCount})),
      overflow:document.documentElement.scrollWidth > innerWidth + 2,
      scrollWidth:document.documentElement.scrollWidth, viewport:innerWidth};
  });
}
async function download(page, selector, expectedTrace) {
  const event = page.waitForEvent('download', {timeout:15000});
  await page.locator(selector).click();
  const file = await event;
  const location = await file.path();
  const data = fs.readFileSync(location);
  assert(data.length > 0, 'Empty download ' + selector);
  if (expectedTrace) assert(data.toString('utf8').includes(expectedTrace), 'Selected Trace missing from download');
  return {selector, filename:file.suggestedFilename(), bytes:data.length, selected_trace_verified:!!expectedTrace};
}
async function interactions(page, spec) {
  if (spec.kind === 'overview') {
    assert.equal(await page.locator('#run-filter option').count(), runIds.length + 1);
    await page.selectOption('#run-filter', runIds[0]);
    assert.equal(await page.evaluate(() => selected().length), 1);
    const filtered = await registry(page); assert(filtered.valid, JSON.stringify(filtered));
    await page.locator('#reset').click();
    assert.equal(await page.evaluate(() => selected().length), runIds.length);
    return {run_filter:'passed', summary_download:await download(page, '#downloads a')};
  }
  const config = {
    read:{rows:'#trace-table tr[data-id]', search:'#trace-search', reset:'#reset-filter', download:'#download-selected-trace', selected:() => selectedId},
    write:{rows:'#trace-table tr.pick', search:'#search', reset:'#reset', download:'#download-one', selected:() => selected?.trace_id},
    triage:{rows:'#top-trace-table tr[data-trace]', search:'#trace-search', reset:'#reset-filter', download:'#download-selected-raw', selected:() => selectedTraceId},
    numa:{rows:'#trace-table tr[data-id]', search:null, reset:null, download:'#download-filtered', selected:null}
  }[spec.kind];
  const count = await page.locator(config.rows).count();
  if (!count) {
    const text = await page.locator('body').innerText();
    assert(/未观测|没有匹配|无匹配|无可用|没有.*Trace/.test(text), 'Empty page lacks explicit missing-data state');
    return {trace_interaction:'not_applicable_no_rows', reason:spec.run.includes('-off-')?'cacheoff SDK read/write is expected not applicable':'no source rows', downloads:'not_applicable'};
  }
  if (config.search) {
    await page.fill(config.search, '__ovyr_browser_nonexistent_trace__');
    await page.waitForTimeout(100);
    assert.equal(await page.locator(config.rows).count(), 0, 'Search must remove nonmatching rows');
    await page.locator(config.reset).click();
    assert((await page.locator(config.rows).count()) > 0, 'Reset must restore source rows');
  } else {
    const choices = await page.locator('#f-op option').evaluateAll(nodes => nodes.map(node => node.value));
    if (choices.length > 1) {await page.selectOption('#f-op', choices[1]); await page.selectOption('#f-op', '');}
  }
  await page.locator(config.rows).first().click();
  const selectedTrace = config.selected ? await page.evaluate(config.selected) : await page.locator(config.rows).first().getAttribute('data-id');
  assert(selectedTrace, 'Trace click did not select a real Trace');
  const downloaded = await download(page, config.download, selectedTrace);
  await initializeCharts(page);
  const health = await registry(page); assert(health.valid, JSON.stringify(health));
  return {trace_click:'passed', selected_trace:selectedTrace, filter_reset:config.search?'passed':'operation_selector_checked', download:downloaded};
}
(async () => {
  try {
    let base = options['base-url'];
    if (!base) {
      server = http.createServer((req,res) => {
        const file = path.resolve(root, '.' + decodeURIComponent(new URL(req.url, 'http://localhost').pathname));
        if (!file.startsWith(root + path.sep) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {res.writeHead(404);res.end('not found');return;}
        res.setHeader('Content-Type', ({'.html':'text/html; charset=utf-8','.js':'application/javascript','.css':'text/css','.json':'application/json'})[path.extname(file)] || 'application/octet-stream');
        fs.createReadStream(file).on('error',()=>res.destroy()).pipe(res);
      });
      await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
      base = 'http://127.0.0.1:' + server.address().port + '/';
    }
    if (!base.endsWith('/')) base += '/';
    result.actual_base_url = base;
    browser = await chromium.launch({headless:true,executablePath:chromiumExecutable,args:['--no-sandbox','--no-proxy-server']});
    result.browser_version = browser.version();
    for (const spec of pages) {
      const page = await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
      page.setDefaultTimeout(45000);
      const errors = [], missing = [];
      page.on('pageerror', error => errors.push(String(error)));
      page.on('response', response => {if (response.status() >= 400) missing.push({url:response.url(),status:response.status()});});
      const entry = {...spec, url:new URL(spec.file,base).href, widths:[], errors, missing};
      result.current_page = {run:spec.run,kind:spec.kind,url:entry.url}; save();
      await page.goto(entry.url,{waitUntil:'domcontentloaded',timeout:240000});
      await page.waitForFunction(() => typeof ReportRegistry !== 'undefined',null,{timeout:120000});
      for (const width of result.widths) {
        await page.setViewportSize({width,height:1000});
        await initializeCharts(page);
        const health = await registry(page);
        entry.widths.push({width,...health});
        assert(health.valid, JSON.stringify({spec,width,health}));
        assert(!health.overflow, JSON.stringify({spec,width,overflow:health}));
        assert.deepEqual(errors, []);
      }
      await page.setViewportSize({width:1440,height:1000});
      await initializeCharts(page);
      entry.interactions = await interactions(page,spec);
      assert.deepEqual(errors, []);
      assert.deepEqual(missing, []);
      entry.status = 'passed';
      result.checks.push(entry); save();
      console.log(JSON.stringify({page:spec.file,kind:spec.kind,status:entry.status,completed:result.checks.length,total:pages.length}));
      await page.close();
    }
    result.status = 'passed';
    delete result.current_page;
  } catch (error) {
    result.status = 'failed'; result.errors.push(String(error.stack || error)); throw error;
  } finally {
    result.finished_at = new Date().toISOString(); save();
    if (browser) await browser.close();
    if (server) await new Promise(resolve => server.close(resolve));
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
