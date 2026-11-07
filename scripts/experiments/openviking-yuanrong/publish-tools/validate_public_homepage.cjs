#!/usr/bin/env node
// Read-only public browser acceptance. Run only after the publication is installed.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const {chromium} = require(process.env.OVYR_PLAYWRIGHT_MODULE || '/home/t14s/.nvm/versions/node/v22.22.1/lib/node_modules/openclaw/node_modules/playwright-core');
const options = {};
for (let i = 2; i < process.argv.length; i += 2) options[process.argv[i].replace(/^--/,'')] = process.argv[i + 1];
assert(options.output, 'usage: --output new-receipt.json [--base-url https://yche.me]');
const output = path.resolve(options.output);
assert(!fs.existsSync(output), 'Preserve existing QA receipt; choose a fresh output path');
const base = new URL(options['base-url'] || 'https://yche.me');
assert(['http:','https:'].includes(base.protocol) && !base.username && !base.password);
const newPage = 'perf/openviking-yuanrong-e2e-20261106.html';
const related = ['research/openviking-landscape-20261020.html','research/openviking-yuanrong-provider-review-20261106.html'];
const marker = 'ovyr-e2e-experiment-20261106';
const version = 'public-homepage-qa-' + Date.now();
const urlFor = file => {const url = new URL('/' + file,base);url.searchParams.set('v',version);return url.href;};
let browser;
const result = {status:'running',started_at:new Date().toISOString(),base_url:base.origin,page:newPage,widths:[1440,390],checks:[],
  validator_sha256:crypto.createHash('sha256').update(fs.readFileSync(__filename)).digest('hex'),scope:'Read-only public homepage search/card click and two related links; no auth changes, publishing, downloads or writes to site'};
const save = () => fs.writeFileSync(output, JSON.stringify(result,null,2) + '\n');
async function layout(page,label,width) {
  const measured = await page.evaluate(() => ({viewport:innerWidth,scroll_width:document.documentElement.scrollWidth,overflow:document.documentElement.scrollWidth>innerWidth+2}));
  assert.equal(measured.viewport,width);assert(!measured.overflow,label+' '+JSON.stringify(measured));return measured;
}
async function goto(page,url) {
  const response = await page.goto(url,{waitUntil:'domcontentloaded',timeout:120000});
  assert(response && response.ok(), 'HTTP failed: '+url+' '+response?.status());
}
async function waitReport(page,width) {
  await page.waitForFunction(() => window.__reportReady === true,null,{timeout:90000});
  await page.waitForSelector('main.yche-compact-main',{timeout:45000});
  await page.waitForTimeout(450);
  assert.equal(await page.locator('main section > h2').count(),6);
  assert.equal(await page.locator('.ov-nav a[href^="#s"]').count(),6);
  return layout(page,'new-report',width);
}
async function clickToReport(page,link,width) {
  await Promise.all([page.waitForURL(url => url.pathname === '/' + newPage,{waitUntil:'domcontentloaded',timeout:120000}),link.click()]);
  assert.equal(new URL(page.url()).pathname,'/'+newPage);
  return waitReport(page,width);
}
(async()=>{
 try {
  save();
  browser = await chromium.launch({executablePath:process.env.OVYR_CHROME_EXECUTABLE || '/home/t14s/.cache/puppeteer/chrome/linux-148.0.7778.97/chrome-linux64/chrome',headless:true,args:['--no-sandbox','--no-proxy-server']});
  result.browser_version = browser.version();
  for (const width of result.widths) {
   const page = await browser.newPage({viewport:{width,height:1000}});
   const errors=[];page.on('pageerror',error=>errors.push(String(error)));page.setDefaultTimeout(45000);
   result.current_check={kind:'homepage',width};save();
   await goto(page,urlFor(''));
   await page.waitForFunction(() => typeof P !== 'undefined' && Array.isArray(P) && document.querySelector('#content-area .card'));
   const entries = await page.evaluate(target => P.filter(item=>item.p===target),newPage);
   assert.equal(entries.length,1,'Homepage P must contain exactly one new entry');
   assert.equal(entries[0].c,'perf');assert.equal(entries[0].g,'trace');
   const initialLayout = await layout(page,'homepage',width);
   await page.fill('#search','__ovyr_no_matching_catalog_entry__');
   await page.waitForFunction(() => document.querySelectorAll('#content-area .card-link').length === 0);
   await page.fill('#search','OpenViking');
   await page.waitForFunction(target => [...document.querySelectorAll('#content-area .card-link')].filter(a=>new URL(a.href).pathname === '/'+target).length === 1,newPage);
   const cards = page.locator('#content-area .card-link[href="/'+newPage+'"]');
   assert.equal(await cards.count(),1,'Search must render exactly one new report card');
   const cardText = await cards.locator('..').innerText();
   assert(/OpenViking/.test(cardText) && /Yuanrong|元戎/.test(cardText),cardText);
   const searchLayout = await layout(page,'homepage-search',width);
   const reportLayout = await clickToReport(page,cards.locator('..').locator('a.ctitle'),width);
   assert.deepEqual(errors,[],'Homepage/report page errors');
   result.checks.push({kind:'homepage-search-and-click',width,status:'passed',catalog_unique_entry:true,entry:entries[0],empty_search_verified:true,query:'OpenViking',search_unique_card:true,actual_card_clicked:true,initial_layout:initialLayout,search_layout:searchLayout,report_layout:reportLayout,errors});save();
   await page.close();
   for (const file of related) {
    const old = await browser.newPage({viewport:{width,height:1000}}),oldErrors=[];
    old.on('pageerror',error=>oldErrors.push(String(error)));old.setDefaultTimeout(45000);
    result.current_check={kind:'related-link',width,file};save();
    await goto(old,urlFor(file));
    await old.waitForSelector('body.yche-compact-page',{timeout:45000});await old.waitForSelector('.content-area.ov-main',{timeout:45000});await old.waitForTimeout(600);
    const panel = old.locator('#'+marker);assert.equal(await panel.count(),1,'One related callout per old page');
    const anchor = panel.locator('a');assert.equal(await anchor.count(),1);
    const target = new URL(await anchor.getAttribute('href'),old.url());assert.equal(target.pathname,'/'+newPage);
    const before = await layout(old,'related-page',width);
    const after = await clickToReport(old,anchor,width);
    assert.deepEqual(oldErrors,[],'Related/report page errors');
    result.checks.push({kind:'related-link',width,file,status:'passed',unique_callout:true,href:target.href,actual_link_clicked:true,related_layout:before,report_layout:after,errors:oldErrors});save();await old.close();
   }
  }
  result.status='passed';delete result.current_check;
 } catch(error) {result.status='failed';result.error=String(error.stack||error);throw error;}
 finally {result.finished_at=new Date().toISOString();save();if(browser)await browser.close();console.log(JSON.stringify({status:result.status,checks:result.checks.length,output}));}
})().catch(()=>process.exit(1));
