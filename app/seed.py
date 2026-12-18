"""Demo data. Fictional names only (A-31). Complaints are created by running the REAL transitions
with the clock moved back, so every row has a genuine audit trail, SLA clocks and notifications.

Ahmed (the reference story) starts with no active complaint: the presenter submits it live
with report MD-7781240, which the mock provider knows.
"""
import hashlib
from datetime import date, datetime, time, timedelta

from werkzeug.security import generate_password_hash

from .domain import clock as clk
from .domain.calendar import BusinessCalendar
from .extensions import db
from .models import (BeneficiaryProfile, Category, CategoryKeyword, CommitteeDivision, Complaint, DecisionAction,
                     Escalation, Evidence, Holiday, MockProviderTicket, Provider, ProviderApiKey, Request,
                     SlaClock, SlaPolicy, StaffLeave, Team, User, UserRole)

DEMO_PASSWORD = "Demo@1234"
DEMO_API_KEY = "cms_demo_mada_0123456789abcdef"     # printed by `flask seed`; stored hashed only


def _user(kind, name, roles, email=None, mobile=None, team=None, provider=None):
    u = User(kind=kind, full_name=name, email=email, mobile=mobile, team_id=team.id if team else None,
             provider_id=provider.id if provider else None, password_hash=generate_password_hash(DEMO_PASSWORD))
    db.session.add(u)
    db.session.flush()
    for r in roles:
        db.session.add(UserRole(user_id=u.id, role=r))
    return u


def _beneficiary(name, mobile, id_number, btype="citizen", email=None):
    u = _user("beneficiary", name, ["beneficiary"], email=email, mobile=mobile)
    db.session.add(BeneficiaryProfile(user_id=u.id, beneficiary_type=btype,
                                      id_type={"citizen": "national_id", "resident": "iqama", "visitor": "passport"}[btype],
                                      id_number=id_number, verified_via="nafath" if btype != "visitor" else "mobile_otp"))
    return u


def seed() -> dict:
    if User.query.first():
        return {"skipped": "database already has data (use `flask init-db --force` first)"}
    today = clk.today()
    cal = BusinessCalendar()

    # ---- organisation
    t_triage = Team(name="فريق الفرز", kind="triage")
    t_billing = Team(name="الفوترة والأسعار", kind="study")
    t_quality = Team(name="الجودة والتغطية", kind="study")
    t_privacy = Team(name="الخصوصية", kind="study")
    t_lic = Team(name="الترخيص والالتزام", kind="internal_dept")
    t_qm = Team(name="قياس الجودة", kind="internal_dept")
    db.session.add_all([t_triage, t_billing, t_quality, t_privacy, t_lic, t_qm])
    mada = Provider(name="مدى للاتصالات", sector="telecom", integration_mode="api_portal",
                    verify_endpoint="https://mock-mada.local/api/tickets/verify")
    ofoq = Provider(name="أفق للاتصالات", sector="telecom", integration_mode="api_portal",
                    verify_endpoint="https://mock-ofoq.local/api/tickets/verify")
    wadi = Provider(name="شبكة الوادي", sector="telecom", integration_mode="portal")
    najm = Provider(name="نجم سات", sector="space", integration_mode="portal")
    sahaba = Provider(name="سحابة الشرق", sector="tech", integration_mode="portal")
    db.session.add_all([mada, ofoq, wadi, najm, sahaba])
    db.session.flush()

    staff = dict(
        noura=_user("staff", "نورة الدوسري", ["triage"], "noura@cms.example", team=t_triage),
        faisal=_user("staff", "فيصل المطيري", ["lead", "triage"], "faisal@cms.example", team=t_triage),
        khalid=_user("staff", "خالد العتيبي", ["lead"], "khalid@cms.example", team=t_billing),
        sara=_user("staff", "سارة القحطاني", ["researcher"], "sara@cms.example", team=t_billing),
        mohammed=_user("staff", "محمد الغامدي", ["researcher"], "mohammed@cms.example", team=t_billing),
        lama=_user("staff", "لمى الشمري", ["researcher"], "lama@cms.example", team=t_billing),
        hessa=_user("staff", "حصة السبيعي", ["lead"], "hessa@cms.example", team=t_quality),
        yousef=_user("staff", "يوسف المالكي", ["researcher"], "yousef@cms.example", team=t_quality),
        omar=_user("staff", "عمر الحربي", ["dept"], "omar@cms.example", team=t_lic),
        fahad=_user("staff", "فهد الزهراني", ["committee"], "fahad@cms.example"),
        rima=_user("staff", "ريما العنزي", ["delegate"], "rima@cms.example"),
        bader=_user("staff", "بدر القرني", ["manager"], "bader@cms.example"),
        hind=_user("staff", "د. هند المطيري", ["exec"], "hind@cms.example"),
        majed=_user("staff", "ماجد السالم", ["admin"], "majed@cms.example"),
    )
    t_triage.lead_user_id, t_billing.lead_user_id, t_quality.lead_user_id = (
        staff["faisal"].id, staff["khalid"].id, staff["hessa"].id)
    reem = _user("provider", "ريم السبيعي", ["provider"], "complaints@mada.example", provider=mada)
    _user("provider", "سامي الدوسري", ["provider"], "care@ofoq.example", provider=ofoq)
    _user("provider", "نوف القحطاني", ["provider"], "support@wadi.example", provider=wadi)
    db.session.add(StaffLeave(user_id=staff["lama"].id, starts_on=today - timedelta(days=2), ends_on=today + timedelta(days=12)))

    ahmed = _beneficiary("أحمد الشهري", "0551284821", "1087654321", email="ahmed@example.com")
    others = [_beneficiary(n, m, i) for n, m, i in [
        ("منى العمري", "0503118842", "1092233441"), ("عبدالله الزهراني", "0567712093", "1076543210"),
        ("سلمان الحربي", "0548821107", "1065432198"), ("هيفاء الشمري", "0531145508", "1054321987"),
        ("تركي العنزي", "0592214730", "1043219876"), ("ريم الدوسري", "0559003317", "2134567890", ),
    ]]

    # ---- configuration
    def cat(name, label, team, words, sectors=("telecom",), sensitive=False, out=None):
        c = Category(name=name, public_label=label, sectors=list(sectors), default_team_id=team.id if team else None,
                     always_sensitive=sensitive, out_of_scope_to=out)
        db.session.add(c)
        db.session.flush()
        for w in words:
            db.session.add(CategoryKeyword(category_id=c.id, keyword=w))
        return c

    c_bill = cat("الفوترة والرسوم", "مبلغ غير صحيح، أو رسوم لا تعرف سببها", t_billing,
                 ["فاتورة", "رسوم", "مبلغ", "خصم"], ("telecom", "space"))
    c_unreq = cat("خدمات مفعّلة دون طلب", "خدمة فُعّلت دون طلبي", t_billing,
                  ["لم أطلب", "تفعيل", "فُعّلت", "باقة إضافية", "اشتراك تلقائي"])
    c_out = cat("انقطاع الخدمة", "الخدمة متوقفة كلياً", t_quality, ["انقطاع", "متوقفة", "لا توجد خدمة"],
                ("telecom", "space", "tech"))
    c_qual = cat("ضعف الجودة أو السرعة", "الخدمة تعمل لكن بشكل سيئ", t_quality, ["بطء", "ضعف", "سرعة", "تقطيع"],
                 ("telecom", "space", "tech"))
    cat("نقل الرقم", "نقل رقمك لشركة أخرى تأخر أو رُفض", t_billing, ["نقل الرقم"])
    c_priv = cat("الخصوصية والبيانات الشخصية", "مثل تسريب بياناتك أو استخدامها دون إذن", t_privacy,
                 ["تسريب", "بياناتي", "خصوصية"], ("telecom", "space", "tech"), sensitive=True)
    cat("البريد والطرود", "ليست من اختصاص المنصة", None, ["بريد", "طرد", "شحنة"], (), out="الهيئة العامة للنقل")

    for clock_, days, cx in [("triage", 2, None), ("completion", 5, None), ("referral", 5, None), ("evaluation", 5, None),
                             ("assignment", 1, None), ("study", 7, "simple"), ("study", 10, "medium"),
                             ("study", 15, "complex"), ("approval", 2, None), ("committee", 10, None),
                             ("delegate", 3, None), ("request", 5, None)]:
        db.session.add(SlaPolicy(clock=clock_, complexity=cx, workdays=days, valid_from=datetime(2026, 1, 1)))
    for d, n in [(date(2026, 9, 23), "اليوم الوطني"), (date(2027, 2, 22), "يوم التأسيس")]:
        db.session.add(Holiday(day=d, name=n))
    db.session.add_all([CommitteeDivision(name="الدائرة الأولى", weekdays=["sun", "tue"]),
                        CommitteeDivision(name="الدائرة الثانية", weekdays=["mon", "wed"])])
    db.session.add(ProviderApiKey(provider_id=mada.id, key_prefix=DEMO_API_KEY[:9] + "…" + DEMO_API_KEY[-4:],
                                  key_hash=hashlib.sha256(DEMO_API_KEY.encode()).hexdigest()))

    def back(n):            # n workdays before today
        d = today
        for _ in range(n):
            d -= timedelta(days=1)
            while d.weekday() not in (6, 0, 1, 2, 3):
                d -= timedelta(days=1)
        return d

    # mock provider tickets (A-26): Ahmed's report is 7 workdays old; MD-7781299 is too recent (B-09c)
    for no, svc, opened, st in [("MD-7781240", "0551284821", back(7), "مغلق: رُفض الاعتراض على الرسوم"),
                                ("MD-7781299", "0551284821", back(2), "مفتوح"),
                                ("MD-7790112", "0503118842", back(12), "مغلق"),
                                ("MD-7790555", "0567712093", back(14), "مغلق")]:
        db.session.add(MockProviderTicket(provider_id=mada.id, report_no=no, service_number=svc, opened_on=opened, status=st))
    for no, svc, opened in [("OF-55120", "0548821107", back(9)), ("OF-55190", "0531145508", back(25)),
                            ("OF-55201", "0592214730", back(30))]:
        db.session.add(MockProviderTicket(provider_id=ofoq.id, report_no=no, service_number=svc, opened_on=opened, status="مغلق"))
    db.session.commit()

    n = _scenarios(today, back, staff, reem, others, mada, ofoq, wadi, najm, c_bill, c_unreq, c_out, c_qual, c_priv, t_lic)
    from .services.outbox import drain
    clk.pin(None if not _was_pinned(today) else today)
    drain(5000)
    return {"users": User.query.count(), "providers": Provider.query.count(), "complaints": Complaint.query.count(),
            "demo password (all users)": DEMO_PASSWORD, "Mada API key (demo)": DEMO_API_KEY,
            "Ahmed": "mobile 0551284821 · Nafath ID 1087654321 · report MD-7781240"}


_PIN_STATE = {}


def _was_pinned(today):
    return _PIN_STATE.get("pinned", False)


def _scenarios(today, back, s, reem, bens, mada, ofoq, wadi, najm, c_bill, c_unreq, c_out, c_qual, c_priv, t_lic):
    from .services import intake, transitions
    from .services.actions import perform

    _PIN_STATE["pinned"] = clk._pinned is not None
    A = transitions.apply

    def at(day, hour=10):
        clk._pinned = day
        return datetime.combine(day, time(hour))

    def complaint(ben, prov, report, svc, subject, desc, cat, day, billed=None, expected=None):
        at(day)
        c = Complaint(beneficiary_id=ben.id, provider_id=prov.id, sector=prov.sector, subject=subject, description=desc,
                      service_number=svc, report_no=report, beneficiary_category_id=cat.id, billed_amount=billed,
                      expected_amount=expected, address_city="الرياض", address_district="الملقا", state="draft")
        db.session.add(c)
        db.session.commit()
        if prov.integration_mode == "api_portal":
            intake.verify(c)
        else:
            c.report_opened_on_claimed = day - timedelta(days=12)
            db.session.commit()
        intake.submit(c, ben)
        return c

    def triage(c, day, complexity="medium", cat=None, sensitive=False, refer=True):
        at(day, 11)
        A(c, "open_triage", s["noura"], "triage", drain=False)
        if c.report_verification == "pending":
            perform(c, "verify_report_manually", s["noura"], "triage", {})
        form = {"complexity": complexity, "category_id": (cat or c.beneficiary_category).id, "sensitive": "1" if sensitive else ""}
        A(c, "refer" if refer else "assign_team", s["noura"], "triage", form, drain=False)

    def provider_reply(c, day, outcome="no_fault", refund=0, body="تمت مراجعة الحساب والرسوم مستحقة."):
        at(day, 13)
        A(c, "respond_referral", reem if c.provider_id == reem.provider_id else None, "provider",
          {"outcome": outcome, "refunded_amount": refund, "body": body, "channel": "api"}, drain=False)

    def reject(c, day):
        at(day, 9)
        A(c, "reject_response", c.beneficiary, "beneficiary",
          {"reasons": ["not_handled", "disagree"], "explanation": "لم يُحل الأمر ولم يُرجع المبلغ."}, drain=False)

    def assign(c, day, who):
        at(day, 10)
        A(c, "assign_researcher", db.session.get(User, c.team.lead_user_id), "lead", {"researcher_id": who.id}, drain=False)

    def result(c, day, who, ptype="accept_compensation", violation=False):
        at(day, 12)
        A(c, "submit_result", who, "researcher", {
            "summary": "اعتراض على رسوم غير متفق عليها.", "facts": "- سجل الشركة يثبت الرسوم.\n- لا يوجد تأكيد من العميل.",
            "analysis": "عبء إثبات الموافقة على مقدم الخدمة.", "recommendation": "إرجاع المبلغ خلال 10 أيام عمل.",
            "proposed_type": ptype, "violation_referral": "1" if violation else ""}, drain=False)

    def approve(c, day):
        at(day, 14)
        A(c, "approve_result", db.session.get(User, c.team.lead_user_id), "lead", {}, drain=False)

    def decide(c, day, via="delegate", actions=("إرجاع المبلغ إلى حساب المستفيد",)):
        at(day, 11)
        role, who = ("delegate", c.delegate) if via == "delegate" else ("committee", s["fahad"])
        A(c, "record_decision", who, role, {"decision_type": "accept_compensation", "body": "قبول الشكوى مع تعويض.",
                                           "actions": list(actions), "implementation_workdays": 10}, drain=False)

    b = bens
    count = 0
    # 1. late in triage (submitted 3 workdays ago, never triaged)
    complaint(b[1], wadi, "WD-30012", b[1].mobile, "ضعف الإنترنت المنزلي منذ أسبوعين",
              "الإنترنت بطيء جداً وضعف في السرعة خصوصاً مساءً.", c_qual, back(3)); count += 1
    # 2. fresh complaint in triage today, privacy suggestion (sensitive)
    complaint(b[2], ofoq, "OF-55120", "0548821107", "تسريب بياناتي في رسالة تسويقية",
              "وصلتني رسالة فيها بياناتي الشخصية من جهة لا أعرفها، وأظن أنه تسريب من الشركة.", c_priv, today); count += 1
    # 3. referred to Mada 2 days ago (provider inbox)
    c3 = complaint(b[0], mada, "MD-7790112", "0503118842", "رسوم تجوال رغم إيقافه", "ظهرت رسوم تجوال في الفاتورة رغم أني أوقفت التجوال.",
                   c_bill, back(3), 420, 150)
    triage(c3, back(2), "simple"); count += 1
    # 4. awaiting evaluation (Mada answered via API)
    c4 = complaint(b[1], mada, "MD-7790555", "0567712093", "خصم رصيد دون سبب", "تم خصم 75 ريال من رصيدي دون أي استخدام.",
                   c_bill, back(6), 75, 0)
    triage(c4, back(5), "simple"); provider_reply(c4, back(1), "resolved", 75, "تم إرجاع 75 ريال إلى رصيد العميل."); count += 1
    # 5. in study with two parallel requests (provider + licensing dept)
    c5 = complaint(b[3], ofoq, "OF-55190", "0531145508", "خدمة محتوى فُعّلت دون طلب", "فُعّلت لي خدمة محتوى برسوم شهرية لم أطلبها، ولم يصلني رمز تفعيل.",
                   c_unreq, back(14), 250, 0)
    triage(c5, back(13)); provider_reply(c5, back(10)); reject(c5, back(9)); assign(c5, back(8), s["sara"])
    at(back(4), 9)
    A(c5, "open_request", s["sara"], "researcher", {"target": "provider", "questions": ["أرفقوا سجل التفعيل كاملاً.", "هل أُرسل رمز تحقق قبل التفعيل؟"]}, drain=False)
    A(c5, "open_request", s["sara"], "researcher", {"target": "dept", "team_id": t_lic.id, "questions": ["هل لدى الشركة مخالفات سابقة مشابهة؟"]}, drain=False)
    count += 1
    # 6. pending approval (Mohammed's result)
    c6 = complaint(b[4], ofoq, "OF-55201", "0592214730", "احتساب رسوم إنهاء عقد مخالفة", "طُلب مني دفع رسوم إنهاء عقد رغم انتهاء مدة الالتزام.",
                   c_bill, back(18), 900, 0)
    triage(c6, back(17)); provider_reply(c6, back(15)); reject(c6, back(14)); assign(c6, back(13), s["mohammed"])
    result(c6, back(1), s["mohammed"]); count += 1
    # 6b. plain in-study case for Sara (provider rejected by the beneficiary, study clock running, nothing pending)
    c6b = complaint(b[2], wadi, "WD-30107", b[2].mobile, "فصل الخدمة رغم سداد الفاتورة",
                    "فُصلت خدمة الجوال يومين رغم أني سددت الفاتورة قبل موعدها، ولدي إيصال السداد.", c_bill, back(8))
    triage(c6b, back(7)); provider_reply(c6b, back(5), body="تأخر تحديث السداد في النظام وأُعيدت الخدمة.")
    reject(c6b, back(4)); assign(c6b, back(3), s["sara"]); count += 1
    # 7. at delegate, 8. at committee (violation referral), 9. implementation with evidence submitted, 10. closed
    stories = []
    for i, (who, ptype, violation) in enumerate([(s["sara"], "accept_compensation", False),
                                                  (s["mohammed"], "accept_compensation", True),
                                                  (s["sara"], "accept_compensation", False),
                                                  (s["mohammed"], "accept_compensation", False)]):
        ben = b[(i + 2) % len(b)]
        no = f"MD-78{i}0{i}11"
        db.session.add(MockProviderTicket(provider_id=mada.id, report_no=no, service_number=ben.mobile, opened_on=back(40 + i), status="مغلق"))
        db.session.commit()
        c = complaint(ben, mada, no, ben.mobile, ["باقة بيانات إضافية لم أطلبها", "تفعيل اشتراك تلقائي في خدمة ترفيه",
                                                  "رسوم خدمة رسائل لم أطلبها", "باقة دولية فُعّلت دون طلب"][i],
                      "فُعّلت خدمة برسوم دون طلبي ولم يصلني رمز تفعيل، والشركة رفضت إرجاع المبلغ.", c_unreq, back(26 + i), 300, 150)
        triage(c, back(25 + i)); provider_reply(c, back(22 + i)); reject(c, back(21 + i)); assign(c, back(20 + i), who)
        result(c, back(6 + i), who, ptype, violation); approve(c, back(5 + i))
        stories.append(c)
        count += 1
    c7, c8, c9, c10 = stories
    decide(c9, back(4)); decide(c10, back(5))
    at(back(2), 10)
    d9 = c9.decision
    perform(c9, "upload_evidence", reem, "provider", {"action_id": d9.actions[0].id, "note": "إشعار دائن"},
            [_FakeUpload("credit-note.pdf", b"%PDF-1.4 demo credit note")])
    d10 = c10.decision
    at(back(1), 10)
    perform(c10, "upload_evidence", reem, "provider", {"action_id": d10.actions[0].id}, [_FakeUpload("refund.pdf", b"%PDF-1.4 demo")])
    perform(c10, "accept_evidence", c10.researcher, "researcher", {"action_id": d10.actions[0].id})
    A(c10, "close_implemented", c10.researcher, "researcher", {}, drain=False)
    perform(c10, "rate_satisfaction", c10.beneficiary, "beneficiary", {"rating": "4", "needed_to_call": "0"})

    # 11. assigned and overdue (no researcher picked for 3 days) -> escalated to the manager by the timer
    c11 = complaint(b[5], najm, "NS-1180", b[5].mobile, "انقطاع الإنترنت الفضائي في المزرعة",
                    "الخدمة متوقفة كلياً منذ 10 أيام.", c_out, back(9))
    triage(c11, back(8), "complex", c_out, refer=False); count += 1

    # 12..: closed history for the dashboard (resolved at referral / implemented / triage-closed)
    hist = 0
    provs = [mada, ofoq, mada, wadi, mada, ofoq, najm]
    for k in range(28):
        p = provs[k % len(provs)]
        ben = b[k % len(b)]
        day0 = back(12 + k)
        cat_ = [c_unreq, c_bill, c_out, c_qual][k % 4] if p.id == mada.id else [c_bill, c_out, c_qual][k % 3]
        no = f"H-{k:03d}"
        if p.integration_mode == "api_portal":
            db.session.add(MockProviderTicket(provider_id=p.id, report_no=no, service_number=ben.mobile, opened_on=day0 - timedelta(days=12), status="مغلق"))
            db.session.commit()
        c = complaint(ben, p, no, ben.mobile, f"{cat_.name}: شكوى سابقة {k + 1}", "شكوى سابقة للعرض في لوحة المؤشرات.", cat_, day0)
        triage(c, back(11 + k), "simple" if k % 3 else "medium")
        if k % 5 == 4:            # provider never answered -> study (timeouts shown in compliance)
            continue
        provider_reply(c, back(9 + k), "resolved" if k % 4 else "no_fault", 100 if k % 4 else 0)
        at(back(8 + k), 9)
        if k % 4:
            A(c, "accept_response", ben, "beneficiary", {}, drain=False)
            perform(c, "rate_satisfaction", ben, "beneficiary", {"rating": str(3 + k % 3), "needed_to_call": "0"})
        hist += 1
    db.session.commit()
    clk._pinned = None
    from .services.timer import tick
    if _PIN_STATE["pinned"]:
        clk._pinned = today
    tick()                      # creates warnings and the overdue escalations as of today
    return count + hist


class _FakeUpload:
    """Minimal werkzeug FileStorage stand-in for seeding."""
    def __init__(self, filename, data):
        self.filename, self._data = filename, data

    def read(self):
        return self._data
