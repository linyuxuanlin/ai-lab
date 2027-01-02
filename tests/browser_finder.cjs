// Start from the public home, with JS disabled. Never contact a product site.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.PW_PATH || 'playwright');
const local = require('./browser_local.cjs');
const offline = process.argv[2] === '--offline';
const base = new URL(offline ? local.origin : process.argv[2] || 'http://127.0.0.1:18770/');
const out = path.resolve(process.env.SCREENSHOT_DIR || 'screenshots');
fs.mkdirSync(out, {recursive: true});

async function check(page) {
  const requests = [];
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === base.origin) return offline ? local.serve(route) : route.fallback();
    requests.push(url.href);
    return route.fulfill({status: 204});
  });
  async function outbound(link, target) {
    assert.equal(await link.getAttribute('href'), target);
    const request = new URL(target);
    request.hash = '';
    await Promise.all([page.waitForRequest(request.href), link.press('Enter')]);
    assert.deepEqual(requests.splice(0), [request.href]);
  }
  async function geometry() {
    const failures = await page.evaluate(() => {
      const elements = document.querySelectorAll('html, .finder, .finder *');
      return [...elements].filter(el => {
        if (!el.clientWidth || el.classList.contains('sr-only')) return false;
        if (el.matches('a, summary, input') && el.clientHeight < 44) return true;
        return el.scrollWidth > el.clientWidth + 1;
      }).map(el => el.outerHTML.slice(0, 80));
    });
    assert.deepEqual(failures, []);
  }
  async function read(name) {
    const url = new URL(name, base);
    return offline ? JSON.parse(local.read(url)) : (await fetch(url)).json();
  }
  const catalog = await read('tool-catalog.json');
  const releases = await read('release-catalog.json');
  const browserOnly = new Set(['creator-brief']);
  assert.equal(catalog.tools.length, 9);
  const chinese = {'inkbook': 'zh', 'job-radar': 'zh/', 'geo-inspector': 'zh', testtrace: 'zh', 'creator-brief': 'zh/'};
  for (const width of [1440, 768, 390, 320]) {
    let intercepted = 0;
    await page.setViewportSize({width, height: 900});
    await page.goto(base.href);
    const entry = page.locator('.intro a[href="/tools/"]');
    assert.ok((await entry.boundingBox()).y < 480);
    await entry.press('Enter');
    await page.waitForURL(new URL('tools/', base).href);
    await page.screenshot({path: path.join(out, 'finder-zh-' + width + '.png'), fullPage: true});
    await page.keyboard.press('Tab');
    await page.keyboard.press('Enter');
    await page.waitForURL('**/tools/#main');
    await page.keyboard.press('Tab');
    assert.ok(await page.locator('[value=zh]:focus-visible').count());
    for (const language of ['zh', 'en']) {
      if (language === 'en') await page.locator('[value=zh]').press('ArrowRight');
      assert.ok(await page.locator('[value=' + language + ']').isChecked());
      assert.equal(await page.locator('h1').innerText(), language === 'en' ? 'Find a tool' : '按任务找工具');
      await geometry();
      if (language === 'en') {
        await page.keyboard.press('Home');
        await page.screenshot({path: path.join(out, 'finder-en-' + width + '.png'), fullPage: true});
      }
      for (const tool of catalog.tools) {
        const id = tool.id;
        const task = page.locator('#' + id);
        await page.locator('#tasks a[href="#' + id + '"]').press('Enter');
        await page.waitForURL('**/tools/#' + id);
        assert.ok(await task.evaluate(n => n === document.activeElement));
        await page.keyboard.press('Tab');
        const suffix = id === 'pcbart-reference' ? (language === 'en' ? 'en/stencilpro/' : 'stencilpro/') : ['photo-workbench', 'resale-kit', 'cyberegg'].includes(id) && language === 'en' ? 'en/' : language === 'zh' && chinese[id] || '';
        const action = task.locator('.start-link a:focus-visible');
        await outbound(action, tool.site + suffix);
        intercepted++;
        await page.keyboard.press('Tab');
        if (browserOnly.has(id)) {
          assert.equal(tool.mcpTransport, null);
          assert.equal(await task.locator('details, summary, code').count(), 0);
          assert.doesNotMatch(await task.innerText(), /CLI|MCP/);
          assert.match(await task.innerText(), /不上传|no input upload/);
        } else {
          const summary = task.locator('summary');
          assert.ok(await summary.evaluate(n => n === document.activeElement));
          await summary.press('Space');
          assert.ok(await task.locator('.local-start').isVisible());
          await geometry();
          await outbound(task.locator('details a').first(), tool.documentation);
          await summary.press('Enter');
          assert.ok(await task.locator('.local-start').isHidden());
          await page.keyboard.press('Tab');
          intercepted++;
        }
        assert.ok(await task.locator('.back-index:focus-visible').count());
        await page.keyboard.press('Enter');
        await page.waitForURL('**/tools/#tasks');
      }
    }
    await page.locator('[value=zh]').click();
    for (const summary of await page.locator('summary').all()) await summary.click();
    await geometry();
    await page.screenshot({path: path.join(out, 'finder-local-' + width + '.png'), fullPage: true});
    for (const {id, artifact} of releases.tools) {
      const link = page.locator('#' + id + ' a[href$="#offline"]');
      assert.equal(await link.count(), artifact ? 1 : 0);
      if (!artifact) continue;
      const summary = page.locator('#' + id + ' summary');
      if (!await link.isVisible()) await summary.click();
      await link.click();
      await page.waitForURL('**/projects/' + id + '/#offline');
      assert.equal(await page.locator('#offline .digest code').textContent(), artifact.sha256);
      await page.goBack();
    }
    assert.equal(intercepted, 34);
    for (const link of await page.locator('header a, footer a').all()) {
      const url = new URL(await link.getAttribute('href'), base);
      await link.click();
      await page.waitForURL(url.href);
      if (url.hash) assert.ok(await page.locator(url.hash).isVisible());
      await page.goBack();
    }
    assert.deepEqual(requests, []);
    console.log('PASS', width, 'px, no JS, bilingual tasks, keyboard,', intercepted, 'intercepted links and release handoffs');
  }
}

(async () => {
  const browser = await chromium.launch(offline ? local.launch : {headless: true, ...(process.env.CHROME_PATH ? {executablePath: process.env.CHROME_PATH} : process.platform === 'darwin' ? {channel: 'chrome'} : {})});
  try {
    const page = await browser.newPage({javaScriptEnabled: false, reducedMotion: 'reduce'});
    page.setDefaultTimeout(5000);
    await check(page);
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
