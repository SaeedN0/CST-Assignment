"""Builds Ahmed's reference complaint on a seeded copy of the demo DB, stage by stage, with the
real services (intake + transitions) and a pinned clock, so deck screenshots all show HIS case.
Usage: DATABASE_URL=sqlite:///.../ahmed.db python story.py <stage>   (stage: submit | refer | study)
"""
import sys
from datetime import date

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2]))
from app import create_app
from app.domain import clock as clk
from app.extensions import db
from app.models import Category, Complaint, Provider, User
from app.services import intake, transitions

DAYS = {"submit": date(2026, 12, 17), "refer": date(2026, 12, 20), "reply": date(2026, 12, 22),
        "reject": date(2026, 12, 23), "assign": date(2026, 12, 24)}

app = create_app()
with app.app_context():
    stage = sys.argv[1]
    ahmed = User.query.filter_by(full_name="أحمد الشهري").one()
    mada = Provider.query.filter(Provider.name.like("%مدى%")).one()
    unreq = Category.query.filter_by(name="خدمات مفعّلة دون طلب").one()
    if stage == "submit":
        clk.pin(DAYS["submit"])
        c = intake.new_draft(ahmed, mada)
        intake.update_draft(c, {
            "subject": "باقة فُعّلت دون طلبي ورفعت فاتورتي",
            "description": "فُعّلت على خطي باقة بيانات إضافية لم أطلبها، فصارت فاتورتي 500 ريال بدل 150. "
                           "بلّغت الشركة قبل أكثر من أسبوع ورفضت اعتراضي.",
            "report_no": "MD-7781240", "service_number": "0551284821", "billing_period": "نوفمبر 2026",
            "address_city": "الرياض", "address_district": "النرجس",
            "billed_amount": "500", "expected_amount": "150", "beneficiary_category_id": str(unreq.id)})
        print(intake.verify(c))
        intake.submit(c, ahmed)
        print("submitted", c.ref_no, c.state)
    else:
        c = Complaint.query.filter_by(beneficiary_id=ahmed.id).order_by(Complaint.id.desc()).first()
        A = transitions.apply
        noura = User.query.filter_by(full_name="نورة الدوسري").one()
        reem = User.query.filter_by(full_name="ريم السبيعي").one()
        if stage == "refer":
            clk.pin(DAYS["refer"])
            A(c, "open_triage", noura, "triage")
            A(c, "refer", noura, "triage", {"complexity": "simple", "category_id": unreq.id, "sensitive": ""})
        elif stage == "study":
            clk.pin(DAYS["reply"])
            A(c, "respond_referral", reem, "provider", {"outcome": "no_fault", "refunded_amount": 0,
              "body": "الباقة فُعّلت عبر رسالة تأكيد من الخط، والرسوم مستحقة.", "channel": "api"})
            clk.pin(DAYS["reject"])
            A(c, "reject_response", ahmed, "beneficiary", {"reasons": ["not_handled", "disagree"],
              "explanation": "لم أرسل أي رسالة تأكيد، ولم يُرجع المبلغ."})
            clk.pin(DAYS["assign"])
            lead = db.session.get(User, c.team.lead_user_id)
            researcher = User.query.filter(User.team_id == c.team_id, User.id != lead.id).first()
            A(c, "assign_researcher", lead, "lead", {"researcher_id": researcher.id})
        db.session.commit()
        print(stage, c.ref_no, c.state)
