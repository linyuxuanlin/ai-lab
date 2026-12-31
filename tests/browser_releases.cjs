// Real navigation with scripts disabled. Route every request locally, including GitHub clicks.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(process.env.PW_PATH || 'playwright');
const root = path.resolve(__dirname, '../public');
const origin = 'https://ai-lab.test';
const catalogPath = '/release-catalog.json';
const catalog = JSON.parse(fs.readFileSync(path.join(root, catalogPath)));
const out = path.resolve(process.env.SCREENSHOT_DIR || 'screenshots');
fs.mkdirSync(out, {recursive: true});

async function check(page) {
  const external = [];
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) {
      external.push(url.href);
      return route.fulfill({status: 204});
    }
    const file = path.join(root, url.pathname, url.pathname.endsWith('/') ? 'index.html' : '');
    return route.fulfill({path: file});
  });
  async function geometry() {
    assert.deepEqual(await page.evaluate(() => {
      const nodes = document.querySelectorAll('html, .dates, #offline, #offline code, .links');
      return [...nodes].filter(n => n.scrollWidth > n.clientWidth + 1).map(n => n.outerHTML.slice(0, 80));
    }), []);
  }
  async function openCatalog() {
    const link = page.getByRole('link', {name: '离线发布目录 JSON'});
    const [response] = await Promise.all([page.waitForResponse(origin + catalogPath), link.click()]);
    assert.equal(response.status(), 200);
    assert.deepEqual(await response.json(), catalog);
    await page.goBack();
  }
  for (const width of [1440, 768, 390, 320]) {
    let releaseLinks = 0;
    await page.setViewportSize({width, height: 900});
    await page.goto(origin);
    await geometry();
    await page.screenshot({path: path.join(out, 'directory-' + width + '.png')});
    await openCatalog();
    const cards = page.locator('.project');
    assert.deepEqual(await cards.evaluateAll(nodes => nodes.map(n => n.dataset.project)), catalog.tools.map(t => t.id));
    for (const {id, name, artifact} of catalog.tools) {
      const card = page.locator('[data-project="' + id + '"]');
      const release = card.locator('a[href$="#offline"]');
      assert.equal(await release.count(), artifact ? 1 : 0);
      const entry = artifact ? release : card.getByRole('link', {name: name + ' 项目详情'});
      await entry.focus();
      await entry.press('Enter');
      await page.waitForURL(origin + '/projects/' + id + '/' + (artifact ? '#offline' : ''));
      await geometry();
      const section = page.locator('#offline');
      assert.ok(await section.isVisible());
      if (artifact) {
        assert.ok((await section.boundingBox()).y < 900);
        assert.equal(await section.locator('.digest code').textContent(), artifact.sha256);
        if (id === 'job-radar') {
          assert.match(await section.innerText(), /职位快照 · 2026\.12\.30 UTC · 8 个招聘板，共 736 条记录/);
          assert.equal(await section.locator('time[datetime="2026-12-31"]').count(), 1);
        }
        await section.screenshot({path: path.join(out, id + '-offline-' + width + '.png')});
        for (const target of [artifact.archiveUrl, artifact.checksumUrl, artifact.releaseUrl]) {
          const link = section.locator('a[href="' + target + '"]');
          assert.ok((await link.boundingBox()).height >= 44);
          await Promise.all([page.waitForRequest(target), link.click()]);
          assert.deepEqual(external.splice(0), [target]);
          releaseLinks++;
        }
      } else {
        assert.match(await section.innerText(), /暂无已核验的离线安装包/);
        assert.equal(await page.locator('a[href*="/releases/"]').count(), 0);
      }
      await openCatalog();
      await page.getByRole('link', {name: '← 返回实验目录'}).click();
      await page.waitForURL(origin + '/#experiments');
    }
    assert.deepEqual(external, []);
    assert.equal(releaseLinks, 18);
    console.log('PASS', width, 'px, JS disabled, 8 projects, 9 catalog links, 18 intercepted release links');
  }
}

(async () => {
  const browser = await chromium.launch({args: ['--single-process', '--in-process-gpu', '--no-zygote',
                                                '--host-resolver-rules=MAP * ~NOTFOUND']});
  try {
    const page = await browser.newPage({javaScriptEnabled: false, reducedMotion: 'reduce'});
    page.setDefaultTimeout(5000);
    await check(page);
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
