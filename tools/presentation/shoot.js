// Screenshot one page as a demo user: node shoot.js <base> <user name> <role|-> <path> <out.png>  (CLICK=<selector> clicks first)
const { chromium } = require('playwright');
(async () => {
  const [B, name, role, url, out] = process.argv.slice(2);
  const b = await chromium.launch();
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, locale: 'ar-SA', deviceScaleFactor: 2 });
  const p = await ctx.newPage();
  await p.goto(B + '/demo');
  await p.locator('form.card', { hasText: name }).first().locator('button').click();
  await p.waitForLoadState('networkidle');
  if (role !== '-') {
    await p.evaluate(async (r) => {
      const fd = new FormData(); fd.append('role', r);
      fd.append('csrf_token', document.querySelector('input[name=csrf_token]').value);
      await fetch('/role', { method: 'POST', body: fd });
    }, role);
  }
  await p.goto(B + url, { waitUntil: "networkidle" }); if (process.env.CLICK) { await p.click(process.env.CLICK); await p.waitForLoadState("networkidle"); }
  await p.screenshot({ path: out, fullPage: true });
  await b.close();
})();
