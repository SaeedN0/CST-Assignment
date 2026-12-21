// Browser pass over the running system (Phase 4 E2E + Phase 5 screenshots), driven like a person:
// it clicks the real buttons, captures every screen for the user manual, and records for each page
// JavaScript errors, console errors, HTTP >= 400 and horizontal overflow at 1440 and 390 px.
//   tools/manual/run.sh   (fresh DB + seed + server on :5077, then this script)
// Output: docs/08-user-manual/img/*.png and docs/testing/browser.json
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const ROOT = path.resolve(__dirname, '../..');
const B = process.env.CMS_URL || 'http://127.0.0.1:5077';
const IMG = path.join(ROOT, 'docs/08-user-manual/img');
const DB = path.join(ROOT, 'instance/cms.db');
fs.mkdirSync(IMG, { recursive: true });
const sql = (q) => JSON.parse(execFileSync('python3', ['-c',
  'import json,sqlite3,sys;print(json.dumps(sqlite3.connect(sys.argv[1]).execute(sys.argv[2]).fetchall()))', DB, q]).toString());

let browser;
const report = { pages: [], flows: [], problems: [] };

async function session(name, role, width = 1440) {
  const ctx = await browser.newContext({ viewport: { width, height: 900 }, locale: 'ar-SA' });
  const p = await ctx.newPage();
  p._errors = [];
  p.on('pageerror', e => p._errors.push('pageerror: ' + e.message));
  p.on('console', m => { if (m.type() === 'error') p._errors.push('console: ' + m.text()); });
  p.on('response', r => { if (r.status() >= 400 && r.url().startsWith(B) && !r.url().includes('/act/')) p._errors.push(`HTTP ${r.status()} ${r.url().replace(B, '')}`); });
  if (name) {
    await p.goto(B + '/demo');
    await p.locator('form.card', { hasText: name }).first().locator('button').click();
    await p.waitForLoadState('networkidle');
    if (role) {
      await p.evaluate(async (r) => {
        const fd = new FormData(); fd.append('role', r);
        fd.append('csrf_token', document.querySelector('input[name=csrf_token]').value);
        await fetch('/role', { method: 'POST', body: fd });
      }, role);
    }
  }
  return p;
}

async function check(p, label) {
  const overflow = await p.evaluate(() => document.scrollingElement.scrollWidth - window.innerWidth);
  const entry = { label, url: p.url().replace(B, ''), width: p.viewportSize().width, errors: [...p._errors], overflow };
  p._errors.length = 0;
  report.pages.push(entry);
  if (entry.errors.length || overflow > 1) report.problems.push(entry);
}

async function shot(p, file, label, full = false) {
  await p.waitForLoadState('networkidle');
  await check(p, label);
  await p.screenshot({ path: path.join(IMG, file + '.png'), fullPage: full });
}

async function visit(p, url, file, label, full = false) {
  await p.goto(B + url, { waitUntil: 'networkidle' });
  if (file) await shot(p, file, label, full); else await check(p, label);
}

async function submit(p, formSel) {
  await Promise.all([p.waitForNavigation({ waitUntil: 'networkidle' }).catch(() => {}),
    p.locator(formSel).first().evaluate(f => f.requestSubmit())]);
}

function flow(name, ok, detail = '') { report.flows.push({ name, ok, detail }); console.log((ok ? 'OK   ' : 'FAIL ') + name + ' ' + detail); }

(async () => {
  browser = await chromium.launch();

  // ---------------- 1. visitor: sign-up and activation (FR-AUTH-01, BUG-10)
  {
    const p = await session();
    await visit(p, '/', '00-home', 'الصفحة العامة', true);
    await visit(p, '/login', '01-login', 'وسائل الدخول');
    await visit(p, '/register', null, 'التسجيل');
    await p.check('input[name=beneficiary_type][value=visitor]');
    await p.fill('#full_name', 'Emma Visitor Brown'); await p.fill('#id_number', 'P9988776');
    await p.fill('#nationality', 'كندية'); await p.fill('#mobile', '0557770001');
    await p.fill('#email', 'emma.visitor@example.com'); await p.fill('#password', 'Visit0r2026'); await p.fill('#password2', 'Visit0r2026');
    await shot(p, '02-register', 'إنشاء حساب', true);
    await submit(p, 'main form, form.card');
    const code = ((await p.locator('body').innerText()).match(/رمز التحقق (\d{6})/) || [])[1];
    await shot(p, '03-activate', 'تفعيل الحساب');
    if (code) { await p.fill('#code', code); await submit(p, 'form.card'); }
    flow('visitor signs up and activates', p.url().includes('/b/'), p.url().replace(B, ''));
    await p.context().close();
  }

  // ---------------- 2. Ahmed: Nafath login and the 5-step complaint (UC-01, UC-02, UC-18)
  let newCid;
  {
    const p = await session();
    await visit(p, '/login/nafath', null, 'نفاذ');
    await p.fill('input[name=national_id]', '1087654321'); await submit(p, 'form');
    await shot(p, '04-nafath', 'نفاذ: رقم التحقق');
    await submit(p, 'form');
    await shot(p, '05-beneficiary-home', 'الشكاوى المقدمة', true);
    await visit(p, '/b/new', '06-new-provider', 'الخطوة 1: مقدم الخدمة');
    await p.locator('label.choice-card', { hasText: 'مدى' }).first().click(); await submit(p, 'main form');   // A-60: one question
    newCid = (p.url().match(/\/c\/(\d+)/) || [])[1];
    await p.fill('input[name=report_no]', 'MD-7781240'); await p.fill('input[name=service_number]', '0551284821');
    await Promise.all([p.waitForNavigation({ waitUntil: 'networkidle' }), p.locator('button[name=do]').first().click()]);
    await shot(p, '07-report-verified', 'الخطوة 2: التحقق من البلاغ');
    const next = p.locator('button[name=do][value=next]');
    if (await next.count()) await Promise.all([p.waitForNavigation({ waitUntil: 'networkidle' }), next.click()]);
    await p.locator('label.choice', { hasText: 'خدمات مفعّلة دون طلب' }).first().click();
    await p.evaluate(() => document.querySelectorAll('details').forEach(d => { d.open = true; }));   // optional parts (A-60)
    await p.fill('input[name=subject]', 'رسوم خدمة لم أطلبها');
    await p.fill('textarea[name=description]', 'ظهرت في فاتورة نوفمبر خدمة بقيمة 60 ريالاً لم أشترك فيها، وراجعت الشركة دون حل.');
    for (const [n, v] of [['billed_amount', '260'], ['expected_amount', '200'], ['address_city', 'الرياض'], ['address_district', 'حي النرجس']]) {
      const l = p.locator(`[name=${n}]`); if (await l.count()) await l.fill(v);
    }
    await shot(p, '08-details', 'الخطوة 3: تفاصيل الشكوى', true);
    await submit(p, 'main form');
    await shot(p, '09-attachments', 'الخطوة 4: المرفقات');
    await Promise.all([p.waitForNavigation({ waitUntil: 'networkidle' }), p.locator('button[name=do][value=next]').click()]);
    const decl = p.locator('input[name=declaration]'); if (await decl.count()) await decl.check();
    await shot(p, '10-review', 'الخطوة 5: المراجعة والإرسال', true);
    await submit(p, 'main form');
    await shot(p, '11-submitted', 'تم الإرسال');
    flow('Ahmed submits a complaint through the wizard', p.url().includes('/done'), p.url().replace(B, ''));
    await p.context().close();
  }

  // ---------------- 3. triage opens, reads the AI suggestion, refers (UC-05)
  {
    const p = await session('نورة الدوسري', 'triage');
    await visit(p, '/staff/', '12-triage-queue', 'قائمة الفرز');
    await visit(p, `/staff/c/${newCid}`, null, 'فتح الشكوى');
    const open = p.locator('form[action$="/act/open_triage"]');
    if (await open.count()) await submit(p, 'form[action$="/act/open_triage"]');
    await shot(p, '13-triage-case', 'الفرز مع الاقتراح الآلي', true);
    const refer = p.locator('form[action$="/act/refer"], button[formaction$="/act/refer"]');
    flow('triage sees refer/assign on the new complaint', (await refer.count()) > 0);
    await p.context().close();
  }

  // ---------------- 4. lead assigns a researcher through the button (retest of BUG-01 in the browser)
  {
    const [row] = sql("SELECT c.id, u.full_name FROM complaints c JOIN teams t ON t.id = c.team_id JOIN users u ON u.id = t.lead_user_id WHERE c.state = 'assigned' ORDER BY c.id LIMIT 1");
    const p = await session(row[1], 'lead');
    await visit(p, '/staff/', '14-lead-list', 'شكاوى الفريق');
    await visit(p, `/staff/c/${row[0]}`, '15-lead-assign', 'إسناد لباحث', true);
    const f = 'form[action$="/act/assign_researcher"]';
    const enabled = (await p.locator(f).count()) > 0;
    if (enabled) await submit(p, f);
    const [st] = sql(`SELECT state FROM complaints WHERE id = ${row[0]}`);
    flow('lead assigns a researcher from the UI (BUG-01)', enabled && st[0] === 'in_study', st[0]);
    await p.context().close();
  }

  // ---------------- 5. researcher, department, committee, delegate, manager, exec, admin, provider screens
  const first = (q) => (sql(q)[0] || [])[0];
  const pages = [
    ['سارة القحطاني', 'researcher', '/staff/', '16-researcher-list', 'الشكاوى المسندة إليّ'],
    ['سارة القحطاني', 'researcher', `/staff/c/${first("SELECT id FROM complaints WHERE state='in_study' AND researcher_id=(SELECT id FROM users WHERE full_name='سارة القحطاني') LIMIT 1")}`, '17-researcher-study', 'الدراسة وطلب الإفادة', true],
    ['سارة القحطاني', 'researcher', `/staff/c/${first("SELECT id FROM complaints WHERE state='awaiting_info' LIMIT 1")}`, '18-researcher-requests', 'طلبات متوازية', true],
    ['عمر الحربي', 'dept', '/staff/', '19-dept-list', 'طلبات الإيضاح'],
    ['عمر الحربي', 'dept', `/staff/c/${first("SELECT complaint_id FROM requests WHERE target='dept' AND status='open' LIMIT 1")}`, '20-dept-answer', 'الرد على الإيضاح', true],
    [first("SELECT u.full_name FROM complaints c JOIN teams t ON t.id=c.team_id JOIN users u ON u.id=t.lead_user_id WHERE c.state='pending_approval' LIMIT 1"), 'lead', `/staff/c/${first("SELECT id FROM complaints WHERE state='pending_approval' LIMIT 1")}`, '21-lead-approve', 'اعتماد النتيجة', true],
    ['فهد الزهراني', 'committee', '/staff/', '22-committee-agenda', 'جدول اللجنة'],
    ['فهد الزهراني', 'committee', `/staff/c/${first("SELECT id FROM complaints WHERE state='at_committee' LIMIT 1")}`, '23-committee-decision', 'تسجيل القرار', true],
    ['ريما العنزي', 'delegate', `/staff/c/${first("SELECT id FROM complaints WHERE state='at_delegate' LIMIT 1")}`, '24-delegate-decision', 'القرار المفوّض', true],
    ['بدر القرني', 'manager', '/staff/escalations', '25-manager-escalations', 'الشكاوى المصعّدة', true],
    ['د. هند المطيري', 'exec', '/staff/dashboard', '26-exec-dashboard', 'لوحة المؤشرات', true],
    ['ماجد السالم', 'admin', '/staff/admin/users', '27-admin-users', 'المستخدمون والأدوار', true],
    ['ماجد السالم', 'admin', '/staff/admin/sla', '28-admin-sla', 'المهل والعطل'],
    ['ماجد السالم', 'admin', '/staff/admin/providers', '29-admin-providers', 'مقدمو الخدمات والتكامل'],
    ['ماجد السالم', 'admin', '/staff/admin/categories', null, 'التصنيفات'],
    ['ريم السبيعي', 'provider', '/p/', '30-provider-inbox', 'صندوق مقدم الخدمة'],
    ['ريم السبيعي', 'provider', `/p/c/${first("SELECT c.id FROM complaints c JOIN inbox_items i ON i.complaint_id=c.id WHERE c.state='referred' AND i.status='open' LIMIT 1")}`, '31-provider-referral', 'الرد على الإحالة', true],
    ['ريم السبيعي', 'provider', `/p/c/${first("SELECT c.id FROM complaints c WHERE c.state='implementation' LIMIT 1")}`, '32-provider-evidence', 'دليل التنفيذ', true],
    ['ريم السبيعي', 'provider', '/p/api', '33-provider-api', 'الربط عبر API'],
  ];
  for (const [who, role, url, file, label, full] of pages) {
    const p = await session(who, role);
    await visit(p, url, file, label, !!full);
    await p.context().close();
  }

  // ---------------- 6. Ahmed follows, evaluates, withdraws (UC-03, UC-17, A-57); mobile width
  {
    const ev = first("SELECT id FROM complaints WHERE state='awaiting_evaluation' LIMIT 1");
    const evOwner = first(`SELECT u.full_name FROM complaints c JOIN users u ON u.id=c.beneficiary_id WHERE c.id=${ev}`);
    const p = await session(evOwner, null);
    await visit(p, `/b/c/${ev}`, '34-beneficiary-evaluate', 'تقييم رد الشركة', true);
    await p.context().close();
    const wd = first("SELECT id FROM complaints WHERE state='in_study' LIMIT 1");
    const wdOwner = first(`SELECT u.full_name FROM complaints c JOIN users u ON u.id=c.beneficiary_id WHERE c.id=${wd}`);
    const q = await session(wdOwner, null);
    await visit(q, `/b/c/${wd}`, '35-beneficiary-timeline', 'متابعة الشكوى والمسار الزمني', true);
    await q.locator('details:has(#wreason) > summary').click();   // the withdraw form is folded (round 3)
    await q.selectOption('#wreason', { index: 1 });
    q.once('dialog', d => d.accept());
    await Promise.all([q.waitForNavigation({ waitUntil: 'networkidle' }).catch(() => {}),
      q.locator('form[action$="/act/withdraw"] button[type=submit]').click()]);
    const [st] = sql(`SELECT state FROM complaints WHERE id = ${wd}`);
    flow('beneficiary withdraws during study with a reason (A-57)', st[0] === 'withdrawn', st[0]);
    await q.context().close();
    const closed = first("SELECT c.id FROM complaints c JOIN decisions d ON d.complaint_id=c.id WHERE c.state='closed' LIMIT 1");
    const owner = first(`SELECT u.full_name FROM complaints c JOIN users u ON u.id=c.beneficiary_id WHERE c.id=${closed}`);
    const m = await session(owner, null, 390);
    await visit(m, '/b/', '36-mobile-home', 'الجوال: الشكاوى المقدمة', true);
    await visit(m, `/b/c/${closed}`, '37-mobile-decision', 'الجوال: القرار والاستبيان', true);
    await m.context().close();
  }

  // ---------------- 7. every page of every user at 390 px (errors and overflow only)
  const users = sql("SELECT u.full_name, r.role FROM users u JOIN user_roles r ON r.user_id=u.id WHERE u.is_active=1 ORDER BY u.id");
  for (const [who, role] of users) {
    const p = await session(who, role, 390);
    await p.goto(B + '/', { waitUntil: 'networkidle' });                  // the landing page of the switched role
    const links = await p.evaluate(() => [...new Set([...document.querySelectorAll('a[href^="/"]')].map(a => a.getAttribute('href')))]
      .filter(h => !/logout|\/file\/|\.csv|\/decision$|\/api\//.test(h)).slice(0, 12));
    for (const l of links) await visit(p, l, null, `390: ${role}`);
    await p.context().close();
  }

  await browser.close();
  const out = { flows: report.flows, pages: report.pages.length, problems: report.problems };
  fs.mkdirSync(path.join(ROOT, 'docs/testing'), { recursive: true });
  fs.writeFileSync(path.join(ROOT, 'docs/testing/browser.json'), JSON.stringify(out, null, 1));
  console.log(`pages ${report.pages.length}, problems ${report.problems.length}, flows ok ${report.flows.filter(f => f.ok).length}/${report.flows.length}`);
  process.exit(report.flows.every(f => f.ok) && !report.problems.length ? 0 : 1);
})();
