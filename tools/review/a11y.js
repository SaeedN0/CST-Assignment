// Accessibility scan of the built prototype with Playwright (pre-installed).
// Runs a WCAG 2.2 AA rule subset in the page; if axe-core is installed in
// tools/review/node_modules (npm install in tools/review), it also runs axe and merges the results.
// Output: JSON on stdout {pages, violations:[{page, rule, impact, count, sample}], axe: bool}
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const PROTO = path.resolve(__dirname, '../../docs/04-wireframes');
const AXE = path.join(__dirname, 'node_modules/axe-core/axe.min.js');

function inPageRules() {
  const out = [];
  const add = (rule, impact, el, note) => out.push({ rule, impact, sample: (note || '') + (el ? (el.outerHTML || '').slice(0, 120) : '') });
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return r.width > 1 && r.height > 1 && cs.visibility !== 'hidden' && cs.display !== 'none' && cs.opacity !== '0';
  };
  const skip = (el) => el.closest('.proto-bar');

  // 3.1.1 language, RTL
  if (!document.documentElement.lang) add('html-lang', 'serious');
  if (document.documentElement.dir !== 'rtl') add('html-dir-rtl', 'moderate');
  // 1.1.1 images
  document.querySelectorAll('img:not([alt])').forEach((e) => add('image-alt', 'critical', e));
  document.querySelectorAll('svg:not([aria-hidden="true"]):not([role="img"])').forEach((e) => add('svg-unlabelled', 'moderate', e));
  // 4.1.2 names of controls
  const name = (el) => (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.textContent || el.title || '').trim();
  document.querySelectorAll('a[href], button').forEach((e) => { if (!skip(e) && !name(e)) add(e.tagName === 'A' ? 'link-name' : 'button-name', 'serious', e); });
  document.querySelectorAll('input:not([type=hidden]), select, textarea').forEach((e) => {
    const labelled = e.getAttribute('aria-label') || e.getAttribute('aria-labelledby') || e.closest('label') ||
      (e.id && document.querySelector(`label[for="${CSS.escape(e.id)}"]`));
    if (!labelled) add('label', 'critical', e);
  });
  // ids
  const ids = {};
  document.querySelectorAll('[id]').forEach((e) => { ids[e.id] = (ids[e.id] || 0) + 1; });
  Object.entries(ids).filter(([, n]) => n > 1).forEach(([id]) => add('duplicate-id', 'moderate', null, id + ' '));
  // structure
  if (document.querySelectorAll('h1').length !== 1) add('page-has-one-h1', 'moderate', null, `h1=${document.querySelectorAll('h1').length} `);
  let last = 0;
  document.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach((h) => { if (skip(h)) return; const l = +h.tagName[1]; if (last && l > last + 1) add('heading-order', 'moderate', h); last = l; });
  if (!document.querySelector('main, [role=main]')) add('landmark-main', 'moderate');
  if (!document.querySelector('a[href^="#"].skip-link, a.skip-link, a[href="#main"]')) add('skip-link', 'moderate');
  // 2.5.8 target size (24px minimum; design system promises 44px)
  document.querySelectorAll('a.btn, button, .icon-btn').forEach((e) => {
    if (skip(e) || !visible(e)) return;
    const r = e.getBoundingClientRect();
    if (r.height < 24 || r.width < 24) add('target-size', 'serious', e, `${Math.round(r.width)}x${Math.round(r.height)} `);
  });
  // 1.4.3 contrast of text against its effective background
  const parse = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(',').map((x) => parseFloat(x)); return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 }; };
  const lum = ({ r, g, b }) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const bgOf = (el) => {
    let layers = [];
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.backgroundImage && cs.backgroundImage !== 'none') return null; // gradient/image: unknown
      const c = parse(cs.backgroundColor);
      if (c && c.a > 0) { layers.push(c); if (c.a >= 1) break; }
    }
    let base = { r: 255, g: 255, b: 255 };
    for (const c of layers.reverse()) base = { r: c.r * c.a + base.r * (1 - c.a), g: c.g * c.a + base.g * (1 - c.a), b: c.b * c.a + base.b * (1 - c.a) };
    return base;
  };
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const seen = new Set();
  let low = 0, sample = '';
  while (walker.nextNode()) {
    const t = walker.currentNode; const el = t.parentElement;
    if (!t.textContent.trim() || !el || seen.has(el) || skip(el) || !visible(el)) continue;
    seen.add(el);
    if (el.closest('.visually-hidden, [aria-hidden="true"]')) continue;
    const cs = getComputedStyle(el); const fg = parse(cs.color); const bg = bgOf(el);
    if (!fg || !bg) continue;
    const L1 = lum(fg), L2 = lum(bg); const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const size = parseFloat(cs.fontSize); const bold = parseInt(cs.fontWeight, 10) >= 700;
    const need = (size >= 24 || (bold && size >= 18.66)) ? 3 : 4.5;
    if (el.closest('[disabled], .is-disabled')) continue; // inactive components are exempt (1.4.3)
    if (ratio < need) { low++; if (!sample) sample = `${ratio.toFixed(2)}:1 "${t.textContent.trim().slice(0, 30)}" `; }
  }
  if (low) out.push({ rule: 'color-contrast', impact: 'serious', sample, count: low });
  return out;
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const useAxe = fs.existsSync(AXE);
  const pages = fs.readdirSync(PROTO).filter((f) => f.endsWith('.html')).sort();
  const violations = [];
  for (const f of pages) {
    const page = await ctx.newPage();
    await page.goto('file://' + path.join(PROTO, f));
    const res = await page.evaluate(inPageRules);
    const grouped = {};
    for (const v of res) {
      const k = v.rule; grouped[k] = grouped[k] || { page: f, rule: k, impact: v.impact, count: 0, sample: v.sample, source: 'playwright-rules' };
      grouped[k].count += v.count || 1;
    }
    if (useAxe) {
      await page.addScriptTag({ path: AXE });
      const axe = await page.evaluate(async () => (await window.axe.run(document, { runOnly: ['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'] })).violations);
      for (const v of axe) grouped['axe:' + v.id] = { page: f, rule: 'axe:' + v.id, impact: v.impact, count: v.nodes.length, sample: (v.nodes[0] || {}).html || '', source: 'axe-core' };
    }
    violations.push(...Object.values(grouped));
    await page.close();
  }
  await browser.close();
  process.stdout.write(JSON.stringify({ pages: pages.length, axe: useAxe, violations }, null, 1));
})().catch((e) => { console.error(e); process.exit(1); });
