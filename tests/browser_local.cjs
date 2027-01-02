// Serve the generated files through Playwright routing when loopback is unavailable.
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname, '../public');
const origin = 'https://ai-lab.test';

function file(url) {
  const target = path.join(root, url.pathname, url.pathname.endsWith('/') ? 'index.html' : '');
  if (url.origin !== origin || !target.startsWith(root + path.sep)) throw Error('Unexpected local route');
  return target;
}

async function serve(route) {
  const url = new URL(route.request().url());
  if (url.origin !== origin) return route.abort('blockedbyclient');
  return route.fulfill({path: file(url)});
}

// Keep Mac background QA on the installed, multi-process Chrome.
// Bundled headless shells and single-process flags have caused native crashes.
const chrome = process.env.CHROME_PATH ? {executablePath: process.env.CHROME_PATH} : process.platform === 'darwin' ? {channel: 'chrome'} : {};
const launch = {headless: true, ...chrome, args: ['--host-resolver-rules=MAP * ~NOTFOUND']};
module.exports = {origin, serve, launch, read: url => fs.readFileSync(file(url), 'utf8')};
