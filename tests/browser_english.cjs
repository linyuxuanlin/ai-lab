// Exercise both home pages offline, including outbound navigation, with no page scripts.
const assert = require('node:assert/strict');
const {chromium} = require(process.env.PW_PATH || 'playwright');
const {origin, read, serve, launch} = require('./browser_local.cjs');
const {projects, legacyProjects, directories} = JSON.parse(read(new URL('/data.json', origin)));
const english = new Set(['creator-brief', 'job-radar', 'testtrace', 'geo-inspector', 'inkbook', 'photo-workbench', 'pcbart-reference', 'resale-kit', 'cyberegg']);
const groups = {
  all: projects.map(p => p.id),
  create: ['creator-brief', 'photo-workbench', 'resale-kit'],
  research: ['job-radar', 'cyberegg', 'inkbook'],
  build: ['testtrace', 'geo-inspector', 'pcbart-reference'],
};

async function geometry(page) {
  const errors = await page.evaluate(() => {
    const elements = document.querySelectorAll('html, header, nav a, .filters label, .launch, .launch-actions, #growth, table, footer');
    return [...elements].filter(el => {
      if (!el.clientWidth) return false;
      if (el.matches('nav a, .launch-actions') && el.clientHeight > 46) return true;
      return el.scrollWidth > el.clientWidth + 1;
    }).map(el => el.outerHTML.slice(0, 90));
  });
  assert.deepEqual(errors, []);
}

async function check(page, width) {
  const outbound = [];
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin === origin) return serve(route);
    outbound.push(url.href);
    return route.fulfill({status: 204});
  });
  await page.goto(origin);
  await geometry(page);
  await page.locator('nav a[href="/en/"]').press('Enter');
  await page.waitForURL(origin + '/en/');
  await geometry(page);
  const images = await page.locator('.capture img').evaluateAll(nodes => nodes.map(img => [
    img.getAttribute('src'), img.closest('a').href === img.src,
    img.naturalWidth, img.naturalHeight, img.clientWidth > 0 && img.clientHeight > 0
  ]));
  assert.deepEqual(images, projects.map(p => ['/assets/' + p.image, true, p.imageWidth, p.imageHeight, true]));
  const score = await page.locator('.score').innerText();
  const all = page.locator('[value=all]');
  const toggle = page.locator('#english-only');
  for (const filtered of [false, true]) {
    if (filtered) await toggle.press('Space');
    assert.equal(await toggle.isChecked(), filtered);
    await all.focus();
    for (const [key, ids] of Object.entries(groups)) {
      if (key !== 'all') await page.keyboard.press('ArrowRight');
      const expected = ids.filter(id => !filtered || english.has(id));
      const current = page.locator('[role=radiogroup] label:has(:checked)');
      assert.equal(await current.locator('input').getAttribute('value'), key);
      if (key !== 'all') {
        const focus = await current.evaluate(el => ({visible: el.matches(':has(:focus-visible)'), outline: getComputedStyle(el).outlineColor, bg: getComputedStyle(el).backgroundColor, width: getComputedStyle(el).outlineWidth}));
        assert.equal(focus.visible, true);
        assert.equal(focus.width, '2px');
        assert.equal(focus.outline, focus.bg);
      }
      assert.equal(await current.locator('span:visible').innerText(), String(expected.length));
      assert.deepEqual(await page.locator('.launch:visible').evaluateAll(nodes => nodes.map(n => n.dataset.project)), expected);
      assert.equal(await page.locator('.score').innerText(), score);
      await geometry(page);
    }
    await all.click();
  }
  await toggle.click();
  assert.deepEqual(outbound, []);
  async function follow(link, url) {
    await Promise.all([page.waitForRequest(url), link.press('Enter')]);
    assert.deepEqual(outbound.splice(0), [url]);
  }
  for (const p of projects) {
    const card = page.locator('[data-project="' + p.id + '"]');
    await follow(card.locator('.primary'), p.site + (['photo-workbench', 'pcbart-reference', 'resale-kit', 'cyberegg'].includes(p.id) ? 'en/' : ''));
    await follow(card.getByText('GitHub'), p.repository);
  }
  await page.locator('nav a[href="#growth"]').click();
  await page.waitForURL(origin + '/en/#growth');
  for (const summary of await page.locator('#growth summary').all()) await summary.click();
  await geometry(page);
  for (const panel of ['#rum', '#edge', '#github']) {
    const rows = page.locator(panel + ' table').first().locator('tbody tr');
    assert.equal(await rows.count(), 9);
    assert.ok(await rows.last().isVisible());
  }
  await follow(page.locator('#more [rel=nofollow]'), directories[0].site);
  await page.locator('#more [href="/#legacy"]').press('Enter');
  await page.waitForURL(origin + '/#legacy');
  assert.equal(legacyProjects.length, 15);
  assert.equal(await page.locator('#legacy .legacy-card').count(), legacyProjects.length);
  await page.goto(origin + '/en/');
  await page.locator('nav .switch').click();
  await page.waitForURL(origin + '/');
  assert.equal(await page.locator('html').getAttribute('lang'), 'zh-CN');
  assert.deepEqual(outbound, []);
  console.log('PASS', width, 'px, no JS, both languages, task filters, links and expanded metrics');
}

(async () => {
  const browser = await chromium.launch(launch);
  try {
    const context = await browser.newContext({javaScriptEnabled: false, reducedMotion: 'reduce'});
    for (const width of [320, 390, 768, 1440]) {
      const page = await context.newPage();
      await page.setViewportSize({width, height: 900});
      page.setDefaultTimeout(5000);
      await check(page, width);
      await page.close();
    }
  } finally {
    await browser.close();
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
