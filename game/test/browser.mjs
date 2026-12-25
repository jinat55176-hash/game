import chromium from '@sparticuz/chromium';
import puppeteer from 'puppeteer-core';

const exe = await chromium.executablePath();
console.log('exe:', exe);
const browser = await puppeteer.launch({
  args: [...chromium.args, '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--no-sandbox'],
  executablePath: exe,
  headless: true,
  defaultViewport: { width: 1280, height: 720 },
});
const page = await browser.newPage();
const logs = [];
page.on('console', (m) => logs.push('[' + m.type() + '] ' + m.text()));
page.on('pageerror', (e) => logs.push('[PAGEERROR] ' + (e.stack || e.message)));
page.on('requestfailed', (r) => logs.push('[REQFAIL] ' + r.url() + ' ' + (r.failure() && r.failure().errorText)));

await page.goto('http://127.0.0.1:8080/index.html', { waitUntil: 'networkidle2', timeout: 45000 });
await new Promise((r) => setTimeout(r, 6000));

const state = await page.evaluate(() => ({
  hasGame: typeof window.__game === 'object' && !!window.__game,
  gameState: window.__game ? window.__game.state : null,
  loaderText: (document.getElementById('loader-text') || {}).textContent,
  loadingVisible: !document.getElementById('screen-loading').classList.contains('hidden'),
  menuVisible: !document.getElementById('screen-menu').classList.contains('hidden'),
  canvasSize: (() => { const c = document.getElementById('c'); return c ? [c.width, c.height] : null; })(),
}));
console.log('STATE', JSON.stringify(state, null, 2));
console.log('LOGS:\n' + logs.slice(0, 40).join('\n'));
await page.screenshot({ path: 'test/shot-menu.png' });
await browser.close();
