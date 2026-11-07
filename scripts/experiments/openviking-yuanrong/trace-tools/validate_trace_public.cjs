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
const expectedFullPages = pages.length;
if(options['focus-kind'] || options['focus-run']) {
  const scoped=pages.filter(page=>(!options['focus-kind']||page.kind===options['focus-kind'])&&(!options['focus-run']||page.run===options['focus-run']));
  pages.splice(0,pages.length,...scoped); assert(pages.length,'Focused scope has no pages');
}
const hashFile=file=>crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const reusedChecks=new Map();
let priorReuseReceipt=null,reusePreparationError=null;
const approvedPriorGates=new Set(['eaae461ec61e815c54dcac9f1ec9357897299fbeea7652bceb45f16170948119','041c46caa158fb53287036311afde099cfa19ee170e0ce2f3c1097610d89f12f']);
const ownLoopbackReceipt=receipt=>{try{const u=new URL(receipt.actual_base_url);return !receipt.requested_base_url&&u.protocol==='http:'&&u.hostname==='127.0.0.1'&&u.pathname==='/'&&!u.search&&!u.hash;}catch{return false;}};
function priorInteractionComplete(check){
  const i=check.interactions;if(!i)return false;
  if(check.kind==='overview')return i.run_filter==='passed'&&i.summary_download?.bytes>0;
  if(i.trace_interaction==='not_applicable_no_rows')return ['read','write'].includes(check.kind)&&check.run?.includes('-off-')&&check.widths.every(w=>w.states.some(s=>s.id==='trace-table'&&s.sourceCount===0&&s.matchedCount===0));
  return i.trace_click==='passed'&&Boolean(i.selected_trace)&&['passed','operation_selector_checked'].includes(i.filter_reset)&&i.download?.bytes>0&&i.download.selected_trace_verified===true;
}
if(options['reuse-from']) {
 try{
  const prior=JSON.parse(fs.readFileSync(options['reuse-from']));
  priorReuseReceipt=prior;
  assert(approvedPriorGates.has(prior.validator_sha256),'Unknown prior gate; execute instead');
  assert(!options['base-url']&&ownLoopbackReceipt(prior),'Only owned loopback HTTP empty-query checks may be inherited');
  const priorRoot=path.resolve(prior.source);
  const oldPackage=JSON.parse(fs.readFileSync(path.join(priorRoot,'package.manifest.json')));
  assert.deepEqual(oldPackage.files,manifest.files,'Relative report/download mappings changed');
  const oldInventory=JSON.parse(fs.readFileSync(path.join(priorRoot,'PUBLIC-FILES.json'))).files;
  const oldAssets=oldInventory.filter(item=>item.path.startsWith('assets/'));
  for(const assetRoot of [priorRoot,root])assert.deepEqual(fs.readdirSync(path.join(assetRoot,'assets')).map(name=>'assets/'+name).sort(),oldAssets.map(item=>item.path).sort(),'Full asset names changed');
  for(const item of oldAssets){assert.equal(hashFile(path.join(priorRoot,item.path)),item.sha256);assert.equal(hashFile(path.join(root,item.path)),item.sha256);}
  for(const check of prior.checks||[]) {
    if(check.status!=='passed'||check.errors?.length||check.missing?.length)continue;
    if(check.reused_from||!priorInteractionComplete(check))continue;
    const spec=pages.find(item=>item.file===check.file);
    if(!spec||spec.kind!==check.kind||spec.run!==check.run)continue;
    const pageURL=new URL(check.url);if(pageURL.hostname!=='127.0.0.1'||pageURL.search||pageURL.hash||pageURL.pathname!=='/'+check.file)continue;
    if(check.widths.length!==3)continue;
    if(![1440,900,390].every(width=>check.widths.some(row=>row.width===width&&row.valid&&!row.overflow)))continue;
    const expected=oldInventory.find(item=>item.path===check.file);assert(expected,'Prior page absent from frozen inventory');
    assert.equal(hashFile(path.join(priorRoot,check.file)),expected.sha256,'Prior tested page changed');
    const currentHash=hashFile(path.join(root,check.file));
    if(currentHash!==expected.sha256)continue;
    reusedChecks.set(check.file,{...check,reused_from:path.resolve(options['reuse-from']),source_sha256:currentHash,
      reuse_proof:{prior_validator_sha256:prior.validator_sha256,assets_compared:oldAssets.length,
        prior_qa_sha256:hashFile(path.resolve(options['reuse-from'])),gate_compatibility:'reviewed exact source SHA; same strict assertions, only async completion wait/timing differ',interaction_evidence_checked:true,
        all_assets_byte_identical:true,html_byte_identical:true,registry_in_same_html_and_assets:true,
        base_semantics:'same relative report tree and empty query over loopback HTTP',prior_root:priorRoot}});
  }
 }catch(error){reusePreparationError=String(error);reusedChecks.clear();}
}
let server, browser;
const result = {status:'running', started_at:new Date().toISOString(), source:root, requested_base_url:options['base-url'] || null,
  validator_sha256:crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex'),
  playwright_module:playwrightModule,chromium_executable:chromiumExecutable,
  expected_runs:runIds.length, expected_pages:pages.length,expected_full_pages:expectedFullPages,
  coverage_mode:options['focus-kind']||options['focus-run']?'focused':'complete',widths:[1440,900,390], checks:[], errors:[]};
result.reuse_preparation_error=reusePreparationError;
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
    const searchStart=performance.now();
    await page.fill(config.search, '__ovyr_browser_nonexistent_trace__');
    await page.waitForFunction(selector=>document.querySelectorAll(selector).length===0,config.rows,{timeout:45000});
    assert.equal(await page.locator(config.rows).count(), 0, 'Search must remove nonmatching rows');
    config.search_ms=performance.now()-searchStart;
    const resetStart=performance.now();
    await page.locator(config.reset).click();
    await page.waitForFunction(selector=>document.querySelectorAll(selector).length>0,config.rows,{timeout:45000});
    assert((await page.locator(config.rows).count()) > 0, 'Reset must restore source rows');
    config.reset_ms=performance.now()-resetStart;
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
  return {trace_click:'passed', selected_trace:selectedTrace, filter_reset:config.search?'passed':'operation_selector_checked',
    async_filter_wait:'condition-based expected row count; 45s bound',search_ms:config.search_ms,reset_ms:config.reset_ms,download:downloaded};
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
    if(priorReuseReceipt){
      const environmentMatches=['browser_version','chromium_executable','playwright_module'].every(key=>priorReuseReceipt[key]===result[key]);
      const scopeMatches=!options['base-url']&&ownLoopbackReceipt(result)&&ownLoopbackReceipt(priorReuseReceipt);
      result.reuse_environment={environment_identical:environmentMatches,loopback_scope_identical:scopeMatches,prior_gate_approved:approvedPriorGates.has(priorReuseReceipt.validator_sha256)};
      if(!environmentMatches||!scopeMatches)reusedChecks.clear();
    }
    for (const spec of pages) {
      if(reusedChecks.has(spec.file)) {
        const reused={...reusedChecks.get(spec.file),url:new URL(spec.file,base).href,execution:'reused_after_full_byte_identity_proof'};
        result.checks.push(reused);save();console.log(JSON.stringify({page:spec.file,status:'reused_verified_bytes',completed:result.checks.length,total:pages.length}));continue;
      }
      const page = await browser.newPage({viewport:{width:1440,height:1000},acceptDownloads:true});
      page.setDefaultTimeout(45000);
      const errors = [], missing = [];
      page.on('pageerror', error => errors.push(String(error)));
      page.on('response', response => {if (response.status() >= 400) missing.push({url:response.url(),status:response.status()});});
      const entry = {...spec, url:new URL(spec.file,base).href, widths:[], errors, missing};
      result.current_page = {run:spec.run,kind:spec.kind,url:entry.url}; save();
      const navigationStart=performance.now();
      await page.goto(entry.url,{waitUntil:'domcontentloaded',timeout:240000});
      entry.navigation_domcontentloaded_ms=performance.now()-navigationStart;
      await page.waitForFunction(() => typeof ReportRegistry !== 'undefined',null,{timeout:120000});
      for (const width of result.widths) {
        const scrollStart=performance.now();
        await page.setViewportSize({width,height:1000});
        await initializeCharts(page);
        const health = await registry(page);
        entry.widths.push({width,all_chart_scroll_and_audit_ms:performance.now()-scrollStart,...health});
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
    result.status = result.coverage_mode==='complete'?'passed':'focused_passed';
    delete result.current_page;
  } catch (error) {
    result.status = 'failed'; result.errors.push(String(error.stack || error)); throw error;
  } finally {
    result.finished_at = new Date().toISOString(); save();
    if (browser) await browser.close();
    if (server) await new Promise(resolve => server.close(resolve));
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
