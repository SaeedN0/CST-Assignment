// Capture every prototype screen with Playwright (pre-installed Chromium).
// Usage: node docs/04-wireframes/_src/screenshots.js [filter]
// Desktop 1440px for all screens; mobile 390px for beneficiary screens. deviceScaleFactor 2.
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');

const root = path.resolve(__dirname, '..');
const out = path.join(root, 'screenshots');
const screens = JSON.parse(fs.readFileSync(path.join(__dirname, 'screens.json'), 'utf8'));
const filter = process.argv[2];

(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const desktop = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });
  const list = [{ file: 'index.html', mobile: false }, ...screens].filter(s => !filter || s.file.includes(filter));
  for (const s of list) {
    const url = 'file://' + path.join(root, s.file);
    const base = s.file.replace('.html', '');
    for (const [ctx, suffix, on] of [[desktop, 'desktop', true], [mobile, 'mobile', s.mobile]]) {
      if (!on) continue;
      const page = await ctx.newPage();
      await page.goto(url);
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({ path: path.join(out, `${base}--${suffix}.png`), fullPage: true });
      await page.close();
    }
    console.log('shot', s.file);
  }
  await browser.close();
})();
