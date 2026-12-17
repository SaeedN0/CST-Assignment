// Captures the three screens used by the "anatomy" (exploded view) section of docs/ecosystem-vision.html
// and prints each hotspot's position as a percentage of the image, so the overlay stays aligned.
// Usage: node docs/04-wireframes/_src/anatomy.js
const { chromium } = require('playwright');
const path = require('path');
const root = path.resolve(__dirname, '..');
const W = 1280, H = 1010;
const SCREENS = {
  'r-02-case': { st: ['.page-head .status'], sla: ['text=مهلة الدراسة'], act: ['text=إعداد النتيجة والتوصية'], lock: ['text=إغلاق الشكوى غير متاح'],
    api: ['text=ردت مدى للاتصالات على طلب الإفادة'], ver: ['text=موثّق'], aud: ['text=السجل (Audit)'] },
  'p-02-referral': { mask: ['text=محجوبة لحماية البيانات'], sla: ['text=متبقٍ يوما عمل'], att: ['text=المرفقات المسموح بمشاركتها'], form: ['#rh'], st: ['.page-head .status'] },
  'b-15-detail': { stages: ['.stages'], next: ['.next-step'], ver: ['text=تحققنا من بلاغك'], lock: ['text=سحب الشكوى غير متاح'], st: ['.page-head .status'], sum: ['text=ملخص الشكوى'] }
};
(async () => {
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: W, height: 1400 }, deviceScaleFactor: 2 });
  const out = {};
  for (const [f, spots] of Object.entries(SCREENS)) {
    const p = await ctx.newPage();
    await p.goto('file://' + path.join(root, f + '.html'));
    await p.addStyleTag({ content: '.proto-bar{display:none!important}' });
    await p.evaluate(() => document.fonts.ready);
    const clip = { x: 0, y: 0, width: W, height: H };
    await p.screenshot({ path: path.join(root, 'thumbs', 'ax-' + f + '.jpg'), type: 'jpeg', quality: 72, clip });
    out[f] = {};
    for (const [k, [sel]] of Object.entries(spots)) {
      const bb = await p.locator(sel).first().boundingBox();
      if (!bb) { out[f][k] = null; continue; }
      out[f][k] = [+(100 * (bb.x + bb.width / 2) / W).toFixed(1), +(100 * (bb.y + bb.height / 2) / H).toFixed(1)];
    }
    await p.close();
  }
  console.log(JSON.stringify(out));
  await b.close();
})();
