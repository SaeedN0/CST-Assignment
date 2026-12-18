// docs/08-user-manual.md -> docs/08-user-manual.pdf (A4, RTL, Plex Arabic embedded), images from the real system.
//   (cd tools/manual && npm install) && node tools/manual/pdf.js
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { marked } = require('marked');

const ROOT = path.resolve(__dirname, '../..');
const DOCS = path.join(ROOT, 'docs');
const FONTS = path.join(DOCS, '04-wireframes/assets/fonts');
const b64 = n => fs.readFileSync(path.join(FONTS, n + '.woff2')).toString('base64');
const fonts = [400, 700].map(w => `
@font-face{font-family:"Plex Arabic";font-weight:${w};src:url(data:font/woff2;base64,${b64('plex-arabic-' + w)}) format("woff2");unicode-range:U+0600-06FF,U+FB50-FDFF,U+FE70-FEFF}
@font-face{font-family:"Plex Arabic";font-weight:${w};src:url(data:font/woff2;base64,${b64('plex-latin-' + w)}) format("woff2");unicode-range:U+0000-00FF,U+2000-206F,U+2190-21FF}`).join('');

(async () => {
  const md = fs.readFileSync(path.join(DOCS, '08-user-manual.md'), 'utf8');
  const body = marked.parse(md).replace(/src="08-user-manual\//g, `src="file://${DOCS}/08-user-manual/`);
  const html = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>${fonts}
    body{font-family:"Plex Arabic",sans-serif;color:#17212B;font-size:11pt;line-height:1.7;margin:0}
    h1{color:#5E1AD5;font-size:22pt;border-bottom:4px solid #5E1AD5;padding-bottom:6px}
    h2{color:#5E1AD5;font-size:16pt;margin-top:22px;break-before:page} h2:first-of-type{break-before:auto}
    h3{font-size:12.5pt} img{max-width:100%;border:1px solid #CBD3DA;border-radius:6px;margin:6px 0}
    table{border-collapse:collapse;width:100%;font-size:9.5pt;margin:8px 0} th,td{border:1px solid #CBD3DA;padding:4px 6px;vertical-align:top}
    th{background:#F0EAFC} code,pre{direction:ltr;unicode-bidi:isolate;font-size:9pt;background:#F8F9FA}
    pre{padding:8px;white-space:pre-wrap} blockquote{border-inline-start:4px solid #5E1AD5;margin:8px 0;padding:4px 12px;background:#F8F5FE}
    a{color:#5E1AD5}</style></head><body>${body}</body></html>`;
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const tmp = path.join(DOCS, '.manual-print.html');
  fs.writeFileSync(tmp, html);
  await page.goto('file://' + tmp, { waitUntil: 'networkidle' });
  await page.pdf({ path: path.join(DOCS, '08-user-manual.pdf'), format: 'A4', printBackground: true,
    margin: { top: '16mm', bottom: '16mm', left: '14mm', right: '14mm' }, displayHeaderFooter: true,
    headerTemplate: '<span></span>',
    footerTemplate: '<div style="font-size:8px;width:100%;text-align:center;color:#6B7785">دليل المستخدم · منصة شكاوى الخدمات · نموذج تدريبي · <span class="pageNumber"></span>/<span class="totalPages"></span></div>' });
  fs.unlinkSync(tmp);
  await browser.close();
  console.log('docs/08-user-manual.pdf');
})();
