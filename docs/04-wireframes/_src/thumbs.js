// Small JPEG previews of key screens for the proposal page (docs/ecosystem-vision.html).
// Usage: node docs/04-wireframes/_src/thumbs.js
const { chromium } = require('playwright');
const path = require('path');
const fs = require('fs');
const root = path.resolve(__dirname, '..');
const out = path.join(root, 'thumbs');
const files = ['index', 'b-09a-verified', 'b-13-confirmation', 't-03-triage', 'b-15-detail', 'p-02-referral',
  'b-16-evaluate', 'r-02-case', 'c-02-decision', 'r-06-followup', 'm-01-dashboard', 'a-03-sla', 'a-04-providers', 'p-01-inbox', 'b-17-closed', 'x-403'];
(async () => {
  fs.mkdirSync(out, { recursive: true });
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  for (const f of files) {
    const page = await ctx.newPage();
    await page.goto('file://' + path.join(root, f + '.html'));
    await page.evaluate(() => document.fonts.ready);
    await page.addStyleTag({ content: '.proto-bar{display:none!important}' });
    await page.screenshot({ path: path.join(out, f + '.jpg'), type: 'jpeg', quality: 70 });
    await page.close();
  }
  await browser.close();
})();
