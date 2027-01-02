const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const P=process.env.PW_PATH||'playwright';const{chromium}=require(P);
const local=require('../tests/browser_local.cjs');
const offline=process.argv[2]==='--offline';
const base=offline ? local.origin+'/' : process.argv[2]||'http://127.0.0.1:18770/';
(async()=>{const out=path.resolve(process.env.SCREENSHOT_DIR||'screenshots');fs.mkdirSync(out,{recursive:true});const browser=await chromium.launch(offline ? local.launch : {headless:true,args:process.env.TEST_PROXY?['--proxy-server='+process.env.TEST_PROXY]:[],executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'});
try {
let count=0, isolatedBeaconMessages=0;
const data=offline ? JSON.parse(local.read(new URL('data.json',base))) : await(await fetch(new URL('data.json',base))).json();
assert.ok(data.projects.length>0);assert.ok(data.directories.length>0);
const pages=[['home',''],['en','en/'],['tools','tools/'],...data.projects.map(p=>[p.id,'projects/'+p.id+'/']),['today-tinker','projects/today-tinker/'],['today-tinker-en','en/projects/today-tinker/'],['method','methodology/']];
const context=await browser.newContext({deviceScaleFactor:1});
for(const w of [1440,768,390,320]){
 const page=await context.newPage();await page.setViewportSize({width:w,height:900});
 if(offline) await page.route('**/*',local.serve);
 // Isolate the separately verified, zone-injected optional Cloudflare RUM script in CI; no effect on production.
 if(process.env.ISOLATE_EDGE_ANALYTICS==='1') await page.route('https://static.cloudflareinsights.com/beacon.min.js/**',r=>r.abort('blockedbyclient'));
 const errors=[];const record=(msg)=>{if(process.env.ISOLATE_EDGE_ANALYTICS==='1'&&msg.includes('https://static.cloudflareinsights.com/beacon.min.js/')&&msg.includes('ERR_BLOCKED_BY_CLIENT')){isolatedBeaconMessages++;return;}errors.push(msg);};page.on('pageerror',e=>errors.push(e.message));page.on('console',m=>{if(m.type()==='error')record(m.text()+' '+(m.location().url||''))});page.on('requestfailed',r=>record(r.failure()?.errorText+' '+r.url()));
 for(const [name,url] of pages){
 const res=await page.goto(new URL(url,base).href,{waitUntil:'networkidle'});assert.equal(res.status(),200);
 assert.equal(await page.locator('h1').count(),1);assert.ok(await page.locator('h1').isVisible());
 const issues=await page.evaluate(()=>({doc:document.documentElement.scrollWidth,vp:innerWidth,bad:[...document.images].filter(i=>!i.complete||i.naturalWidth===0).map(i=>i.src),canon:document.querySelector('link[rel=canonical]')?.href}));
 assert.ok(issues.doc<=issues.vp+1,`horizontal overflow ${name} ${w} ${issues.doc}`);assert.equal(issues.bad.length,0);assert.ok(issues.canon.startsWith('https://ai-lab.wiki-power.com/'));
 const badPreviews=await page.locator('.preview img').evaluateAll(images=>images.filter(img=>{
   const rect=img.getBoundingClientRect(), frame=img.closest('.art').getBoundingClientRect();
   return !rect.width || Math.abs(rect.height-rect.width*img.naturalHeight/img.naturalWidth)>1 ||
     rect.left<frame.left-1 || rect.right>frame.right+1 || rect.top<frame.top-1 || rect.bottom>frame.bottom+1 ||
     img.closest('a').href!==img.src;
 }).map(img=>img.src));
 assert.deepEqual(badPreviews,[],`preview geometry or original link ${name} ${w}`);
 if(name==='home'){assert.equal(await page.locator('.project').count(),data.projects.length);assert.deepEqual(await page.locator('.project').evaluateAll(nodes=>nodes.map(n=>n.dataset.project)),data.projects.map(p=>p.id));assert.equal(await page.locator('.directory-card').count(),data.directories.length);for (const d of data.directories){const card=page.locator('.directory-card').filter({hasText:d.name});assert.equal(await card.getByRole('link',{name:'打开档案'}).getAttribute('href'),d.site);assert.equal(await card.locator('.directory-metric strong').textContent(),d.coverage.status==='ok'?String(d.coverage.recordCount):'—');}assert.equal(await page.getByText('未采集',{exact:true}).count(),2);assert.equal(await page.getByRole('link',{name:'打开工具'}).count(),data.projects.length);
   assert.equal(data.projects.length,9);
   assert.equal(await page.locator('[data-editorial="today-tinker"]').count(),1);
   assert.equal(data.legacyProjects.length,15);
   assert.equal(data.projects[0].id,'creator-brief');
   assert.equal(data.projects[0].index,'09');
   const first=page.locator('.project').first();
   assert.equal(await first.locator('.state').innerText(),'已上线');
   assert.equal(await first.locator('a.button').getAttribute('href'),'https://creator-brief.wiki-power.com/');
   assert.equal(await first.locator('a[href$="#offline"]').count(),0);
 }
 await page.screenshot({path:path.join(out,`${name}-${w}.png`),fullPage:true});count++;
 }
 await page.goto(base);
 await page.keyboard.press('Tab');assert.equal(await page.evaluate(()=>document.activeElement.textContent.trim()),'跳到主要内容');
 await page.getByRole('link',{name:'浏览实验',exact:true}).click();assert.ok(page.url().endsWith('#experiments'));
 await page.getByRole('link',{name:'增长',exact:true}).click();assert.ok(page.url().endsWith('#growth'));
 assert.ok(await page.getByRole('heading',{name:'GitHub 增长观测'}).isVisible());
 const report=page.locator('#growth');
 await report.screenshot({path:path.join(out,`growth-${w}.png`),animations:'disabled'});
 for(const selector of ['.browser-panel','.edge-panel']){
   const links=report.locator(selector+' > table tbody a');
   assert.deepEqual(await links.allTextContents(),data.projects.map(p=>p.name));
 }
 const dateProblems=await report.locator('.search-report tbody td:nth-child(2)').evaluateAll(cells=>cells.filter(cell=>{
   const dates=cell.querySelectorAll('time');
   return dates.length!==2 || [...dates].some(t=>t.getClientRects().length!==1) || cell.scrollWidth>cell.clientWidth+1 ||
     (dates[0].dateTime.slice(0,4)===dates[1].dateTime.slice(0,4) && dates[0].offsetTop!==dates[1].offsetTop);
 }).map(c=>c.textContent));
 assert.deepEqual(dateProblems,[],`Google dates at ${w}`);
 for(const summary of await report.locator('summary').all())await summary.click();
 assert.ok(await report.getByRole('table',{name:'GitHub 公开指标'}).isVisible());
 assert.equal(await report.getByRole('table',{name:/非产品站点/}).count(),2);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),`expanded growth overflow at ${w}`);
 await page.getByRole('link',{name:'查看增长',exact:true}).click();
 assert.ok(page.url().endsWith('#growth'));
 await page.getByRole('link',{name:'实验',exact:true}).click();assert.ok(page.url().endsWith('#experiments'));
 await page.getByRole('link',{name:'Inkbook',exact:true}).first().click();assert.ok(page.url().endsWith('/projects/inkbook/'));await page.getByRole('heading',{name:'Inkbook',exact:true}).waitFor({state:'visible',timeout:15000});
 assert.ok(await page.getByRole('heading',{name:'转换效果'}).isVisible());
 assert.equal(await page.locator('.comparison img').count(),2);
 await page.getByRole('link',{name:'← 返回实验目录'}).click();assert.ok(page.url().endsWith('#experiments'));
 await page.getByRole('link',{name:'数据说明',exact:true}).first().click();assert.ok(page.url().endsWith('/methodology/'));await page.getByRole('heading',{name:'什么不被记录'}).waitFor({state:'visible',timeout:15000});
 assert.deepEqual(errors,[]);await page.close();
}

const sitemap=offline ? local.read(new URL('sitemap.xml',base)) : await(await fetch(new URL('sitemap.xml',base))).text();assert.equal((sitemap.match(/<loc>/g)||[]).length,pages.length);
console.log(`PASS: ${count} viewport/page visual captures, responsive geometry, keyboard/links, data and sitemap${process.env.ISOLATE_EDGE_ANALYTICS==='1'?' (optional edge RUM isolated, '+isolatedBeaconMessages+' expected messages)':''}`);
} finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
