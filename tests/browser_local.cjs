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

const launch = {args: ['--single-process', '--in-process-gpu', '--no-zygote',
                       '--host-resolver-rules=MAP * ~NOTFOUND']};
module.exports = {origin, serve, launch, read: url => fs.readFileSync(file(url), 'utf8')};
