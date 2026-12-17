// Render every Mermaid file under docs/design/{erd,diagrams} to SVG (next to the .mmd).
// Uses the mermaid package installed in tools/design (npm install) and the pre-installed Playwright.
// Usage: node tools/design/render.js [--png <dir>]   (--png also writes PNG previews for review)
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const ROOT = path.resolve(__dirname, '..', '..');
const DIRS = ['docs/design/erd', 'docs/design/diagrams'].map(d => path.join(ROOT, d));
const MERMAID = path.join(__dirname, 'node_modules', 'mermaid', 'dist', 'mermaid.min.js');
const FONTS = path.join(ROOT, 'docs', '04-wireframes', 'assets', 'fonts');
const pngDir = process.argv.includes('--png') ? process.argv[process.argv.indexOf('--png') + 1] : null;

const b64 = name => fs.readFileSync(path.join(FONTS, name + '.woff2')).toString('base64');
const fontCss = [400, 500, 700].map(w => `
@font-face { font-family: "Plex Arabic"; font-weight: ${w};
  src: url(data:font/woff2;base64,${b64('plex-arabic-' + w)}) format("woff2"); unicode-range: U+0600-06FF, U+FB50-FDFF, U+FE70-FEFF; }
@font-face { font-family: "Plex Arabic"; font-weight: ${w};
  src: url(data:font/woff2;base64,${b64('plex-latin-' + w)}) format("woff2"); unicode-range: U+0000-00FF, U+2000-206F, U+2190-21FF; }`).join('\n');

(async () => {
  if (!fs.existsSync(MERMAID)) {
    console.error('mermaid not installed: run `npm install` in tools/design');
    process.exit(1);
  }
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1600, height: 1200 }, deviceScaleFactor: 1 });
  await page.setContent(`<!doctype html><html><head><meta charset="utf-8"><style>${fontCss}
    body { font-family: "Plex Arabic", sans-serif; margin: 0; background: #fff; }</style></head><body><div id="out"></div></body></html>`);
  await page.addScriptTag({ path: MERMAID });
  await page.evaluate(() => document.fonts.load('16px "Plex Arabic"', 'مرحبا').then(() => document.fonts.ready));
  await page.evaluate(() => window.mermaid.initialize({
    startOnLoad: false, securityLevel: 'strict', theme: 'base',
    themeVariables: {
      fontFamily: '"Plex Arabic", "IBM Plex Sans Arabic", Tahoma, sans-serif', fontSize: '15px',
      primaryColor: '#F0EAFC', primaryBorderColor: '#5E1AD5', primaryTextColor: '#17212B',
      secondaryColor: '#ECEEFF', tertiaryColor: '#F8F9FA', lineColor: '#3D4955',
      actorBkg: '#F0EAFC', actorBorder: '#5E1AD5', noteBkgColor: '#FFF3D6', noteBorderColor: '#D99A1E',
      clusterBkg: '#F8F9FA', clusterBorder: '#CBD3DA', edgeLabelBackground: '#FFFFFF',
    },
    flowchart: { htmlLabels: true, curve: 'basis' },
    er: { useMaxWidth: false }, sequence: { useMaxWidth: false, mirrorActors: false },
  }));

  let n = 0;
  for (const dir of DIRS) {
    if (!fs.existsSync(dir)) continue;
    for (const f of fs.readdirSync(dir).filter(x => x.endsWith('.mmd')).sort()) {
      const src = fs.readFileSync(path.join(dir, f), 'utf8');
      const id = 'd' + f.replace(/[^a-z0-9]/gi, '');
      const svg = await page.evaluate(async ({ id, src }) => {
        const { svg } = await window.mermaid.render(id, src);
        return svg;
      }, { id, src });
      fs.writeFileSync(path.join(dir, f.replace('.mmd', '.svg')), svg);
      if (pngDir) {
        fs.mkdirSync(pngDir, { recursive: true });
        await page.evaluate(s => { document.getElementById('out').innerHTML = s; }, svg);
        const el = await page.$('#out svg');
        await el.screenshot({ path: path.join(pngDir, f.replace('.mmd', '.png')) });
      }
      n++;
      console.log('rendered', path.relative(ROOT, path.join(dir, f)));
    }
  }
  await browser.close();
  console.log(`${n} diagrams`);
})().catch(e => { console.error(e); process.exit(1); });
