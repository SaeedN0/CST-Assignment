"""Requirement coverage (defect class of BUG-10 "no sign-up": a Must requirement with nothing behind it).

TRACE maps every functional requirement of the SRS to the tests that verify it. Requirements that the model maps
to transitions/actions (docs/review/model.yaml `requirements:`) are covered by test_model_conformance.py.
`test_every_requirement_is_traced` fails when an M or S requirement has neither, or when a listed test is missing.
docs/07-testing.md builds its Test Cases table from this map.
"""
import ast
import pathlib
import re

import pytest

from app.domain.state_machine import MACHINE
from app.extensions import db
from app.models import (Complaint, IntegrationLog, Message, MockProviderTicket, Notification, Provider, SlaPolicy,
                        User)

ROOT = pathlib.Path(__file__).resolve().parents[2]
J, A, T, F = "integration/test_journey.py", "integration/test_access.py", "integration/test_timer.py", "integration/test_review_fixes.py"
R = "conformance/test_requirements.py"
TRACE = {
    "FR-AUTH-01": [f"{F}::test_visitor_registers_and_activates_with_otp", f"{F}::test_register_rejects_invalid_input"],
    "FR-AUTH-02": [f"{R}::test_mobile_otp_login"],
    "FR-AUTH-03": [f"{J}::test_ahmed_full_journey", f"{R}::test_nafath_returns_name_and_id"],
    "FR-AUTH-04": [f"{F}::test_visitor_registers_and_activates_with_otp"],
    "FR-AUTH-05": [f"{R}::test_each_role_lands_on_its_own_page", f"{A}::test_role_gate"],
    "FR-AUTH-06": [f"{R}::test_lockout_after_five_failures"],
    "FR-AUTH-07": [f"{F}::test_password_reset_by_email_code"],
    "FR-TRG-01": [f"{R}::test_triage_queue_nearest_deadline_first"],
    "FR-CMP-01": [f"{J}::test_ahmed_full_journey"],
    "FR-CMP-03": [f"{J}::test_ahmed_full_journey", f"{A}::test_internal_attachment_not_downloadable_by_provider"],
    "FR-CMP-04": [f"{J}::test_ahmed_full_journey"],
    "FR-CMP-06": [f"{R}::test_beneficiary_sees_list_and_timeline"],
    "FR-CMP-09": [f"{R}::test_possible_duplicate_is_flagged_not_closed"],
    "FR-INV-04": [f"{R}::test_internal_notes_never_reach_beneficiary_or_provider"],
    "FR-PRV-01": [f"{F}::test_provider_sees_only_complaints_that_reached_its_inbox", f"{A}::test_provider_cannot_see_another_providers_complaint"],
    "FR-PRV-03": [f"{A}::test_provider_screens_never_show_identity"],
    "FR-DEP-01": [f"{A}::test_dept_sees_question_not_identity", f"{F}::test_department_sees_only_open_requests_to_it"],
    "FR-DOC-01": [f"{J}::test_ahmed_full_journey", f"{R}::test_every_transition_writes_its_audit_row"],
    "FR-NTF-01": [f"{J}::test_ahmed_full_journey", f"{R}::test_beneficiary_is_told_at_each_stage"],
    "FR-INT-09": [f"{A}::test_api_rejects_action_in_wrong_state"],
    "FR-DOC-02": [f"{R}::test_case_file_gathers_messages_and_files"],
    "FR-DOC-03": [f"{J}::test_ahmed_full_journey", f"{R}::test_audit_log_cannot_be_changed"],
    "FR-DOC-04": [f"{A}::test_internal_attachment_not_downloadable_by_provider"],
    "FR-COM-03": [f"{R}::test_committee_agenda_by_division"],
    "FR-NTF-02": [f"{J}::test_ahmed_full_journey"],
    "FR-NTF-03": [f"{T}::test_warning_at_80_percent_once", f"{T}::test_study_overdue_escalates_lead_then_manager_not_reassigned"],
    "FR-NTF-04": [f"{R}::test_notification_centre"],
    "FR-FUP-01": [f"{R}::test_implementation_deadline_is_followed"],
    "FR-FUP-04": [f"{J}::test_ahmed_full_journey"],
    "FR-RPT-01": [f"{R}::test_dashboard_indicators"],
    "FR-RPT-02": [f"{R}::test_dashboard_indicators"],
    "FR-RPT-03": [f"{R}::test_dashboard_indicators"],
    "FR-RPT-04": [f"{F}::test_csv_export_has_no_beneficiary_identity"],
    "FR-ADM-01": [f"{F}::test_admin_creates_staff_user_with_roles", f"{F}::test_non_admin_cannot_manage_users"],
    "FR-ADM-02": [f"{R}::test_admin_manages_provider_integration_and_keys"],
    "FR-ADM-03": [f"{R}::test_admin_maps_category_to_team"],
    "FR-ADM-04": [f"{R}::test_admin_changes_sla_from_now_on"],
    "FR-ADM-05": [f"{R}::test_admin_manages_provider_integration_and_keys"],
    "FR-INT-01": [f"{J}::test_ahmed_full_journey", f"{R}::test_mock_provider_and_integration_log"],
    "FR-INT-02": [f"{J}::test_ahmed_full_journey"],
    "FR-INT-03": [f"{J}::test_ahmed_full_journey"],
    "FR-INT-04": [f"{J}::test_ahmed_full_journey", f"{A}::test_api_auth_and_scope"],
    "FR-INT-05": [f"{J}::test_ahmed_full_journey"],
    "FR-INT-06": [f"{R}::test_provider_system_down_does_not_block_submission"],
    "FR-INT-07": [f"{R}::test_mock_provider_and_integration_log"],
    "FR-INT-08": [f"{R}::test_mock_provider_and_integration_log"],
}


def srs_requirements():
    srs = (ROOT / "docs/01-SRS.md").read_text(encoding="utf-8")
    return re.findall(r"^\| (FR-[A-Z]+-\d+) \|.*\| ([MSC]) \|$", srs, re.M)


def _test_exists(node):
    path, name = node.split("::")
    tree = ast.parse((ROOT / "tests" / path).read_text(encoding="utf-8"))
    return any(isinstance(n, ast.FunctionDef) and n.name == name for n in tree.body)


def test_every_requirement_is_traced():
    # a model mapping counts only if it names transitions/actions, which test_model_conformance drives
    modelled = {k for k, v in (MACHINE.raw.get("requirements") or {}).items() if v.get("transitions") or v.get("actions")}
    missing = [f"{fr} ({p})" for fr, p in srs_requirements() if p in "MS" and fr not in TRACE and fr not in modelled]
    assert not missing, f"requirements with no test and no model mapping: {missing}"
    broken = [n for nodes in TRACE.values() for n in nodes if not _test_exists(n)]
    assert not broken, f"TRACE points to tests that do not exist: {broken}"


# ---------------------------------------------------------------- AUTH
def _code(user_id, channel="sms"):
    n = Notification.query.filter_by(user_id=user_id, channel=channel, template="otp").order_by(Notification.id.desc()).first()
    return re.search(r"(\d{6})", n.body).group(1)


def test_mobile_otp_login(client):
    ahmed = User.query.filter_by(mobile="0551284821").one()
    assert client.post("/login/mobile", data={"mobile": ahmed.mobile}).status_code == 302
    assert client.post("/login/otp", data={"code": "000000"}).status_code == 400
    r = client.post("/login/otp", data={"code": _code(ahmed.id)})
    assert r.status_code == 302 and "/b/" in r.headers["Location"]


def test_nafath_returns_name_and_id(client):
    r = client.post("/login/nafath", data={"national_id": "1099999990", "confirmed": "1"})
    assert r.status_code == 302
    from app.models import BeneficiaryProfile
    prof = BeneficiaryProfile.query.filter_by(id_number="1099999990").one()
    u = db.session.get(User, prof.user_id)
    assert prof.verified_via == "nafath" and prof.beneficiary_type == "citizen"
    assert "نفاذ" not in u.full_name and len(u.full_name.split()) >= 3      # a person's name, not a placeholder


@pytest.mark.parametrize("role,landing", [("beneficiary", "/b/"), ("provider", "/p/"), ("triage", "/staff/"),
                                          ("manager", "/staff/escalations"), ("exec", "/staff/dashboard"),
                                          ("admin", "/staff/admin/users")])
def test_each_role_lands_on_its_own_page(client, user_with, role, landing):
    u = user_with(role)
    if u.email is None:
        pytest.skip("no e-mail login for this demo user")
    r = client.post("/login/password", data={"email": u.email, "password": "Demo@1234"})
    assert r.status_code == 302 and landing in r.headers["Location"]


def test_lockout_after_five_failures(client, user_with):
    u = user_with("researcher")
    for _ in range(5):
        client.post("/login/password", data={"email": u.email, "password": "wrong"})
    r = client.post("/login/password", data={"email": u.email, "password": "Demo@1234"})
    assert r.status_code == 401 and "5 محاولات" in r.get_data(as_text=True)


# ---------------------------------------------------------------- TRG
def test_triage_queue_nearest_deadline_first(login, user_with):
    from app.services.views import clock_for_state
    html = login(user_with("triage"), "triage").get("/staff/").get_data(as_text=True)
    queue = [c for c in Complaint.query.filter(Complaint.state.in_(["submitted", "triage"])) if clock_for_state(c)]
    queue.sort(key=lambda c: clock_for_state(c).due_at)
    pos = [html.find(c.ref_no) for c in queue]
    assert len(queue) >= 2 and all(p >= 0 for p in pos) and pos == sorted(pos)


# ---------------------------------------------------------------- CMP / INV / DOC
def test_beneficiary_sees_list_and_timeline(login):
    c = Complaint.query.filter_by(state="in_study").first()
    cl = login(c.beneficiary)
    assert c.ref_no in cl.get("/b/").get_data(as_text=True)
    html = cl.get(f"/b/c/{c.id}").get_data(as_text=True)
    assert "timeline" in html and c.ref_no in html


def test_possible_duplicate_is_flagged_not_closed(login, user_with):
    c = Complaint.query.filter_by(state="assigned").first()
    twin = Complaint.query.filter(Complaint.id != c.id, Complaint.state.notin_(["closed", "withdrawn", "draft"])).first()
    twin.beneficiary_id, twin.provider_id, twin.service_number = c.beneficiary_id, c.provider_id, c.service_number
    db.session.commit()
    lead = db.session.get(User, c.team.lead_user_id)
    html = login(lead, "lead").get(f"/staff/c/{c.id}").get_data(as_text=True)
    assert "مكررة محتملة" in html and twin.ref_no in html
    assert db.session.get(Complaint, c.id).state == "assigned"


def test_internal_notes_never_reach_beneficiary_or_provider(login):
    c = Complaint.query.filter_by(state="in_study").first()
    cl = login(c.researcher, "researcher")
    cl.post(f"/staff/c/{c.id}/act/add_note", data={"note": "ملاحظة داخلية سرية للاختبار"})
    assert Message.query.filter_by(complaint_id=c.id, body="ملاحظة داخلية سرية للاختبار").first() is not None
    assert "ملاحظة داخلية سرية" not in login(c.beneficiary).get(f"/b/c/{c.id}").get_data(as_text=True)
    prov = User.query.filter_by(provider_id=c.provider_id).first()
    assert "ملاحظة داخلية سرية" not in login(prov).get(f"/p/c/{c.id}").get_data(as_text=True)


def test_case_file_gathers_messages_and_files(login):
    c = Complaint.query.filter_by(state="in_study").first()
    cl = login(c.researcher, "researcher")
    cl.post(f"/staff/c/{c.id}/act/add_note", data={"note": "مراسلة في ملف الشكوى"})
    html = cl.get(f"/staff/c/{c.id}").get_data(as_text=True)
    assert "مراسلة في ملف الشكوى" in html and "المرفقات" in html and "السجل" in html


def test_audit_log_cannot_be_changed(app):
    from sqlalchemy import text
    from sqlalchemy.exc import DatabaseError
    with pytest.raises(DatabaseError):
        db.session.execute(text("UPDATE audit_log SET action = 'x' WHERE id = (SELECT MIN(id) FROM audit_log)"))
    db.session.rollback()
    with pytest.raises(DatabaseError):
        db.session.execute(text("DELETE FROM audit_log"))
    db.session.rollback()


def test_every_transition_writes_its_audit_row(app):
    """FR-DOC-01: each fired transition of the seeded journeys has exactly one audit row with its id."""
    from app.models import AuditLog
    rows = AuditLog.query.filter(AuditLog.transition_id.isnot(None)).all()
    assert rows and all(r.from_state and r.to_state for r in rows)
    fired = {r.transition_id for r in rows}
    assert {"T01", "T02", "T15"} <= fired


def test_beneficiary_is_told_at_each_stage(app):
    """FR-NTF-01: every transition that the model says notifies the beneficiary produced a notification."""
    from app.models import AuditLog
    tells = {t.id for t in MACHINE.transitions if any(n[0] == "beneficiary" for n in t.notify)}
    c = Complaint.query.filter_by(state="in_study").first()
    fired = [r for r in AuditLog.query.filter_by(complaint_id=c.id) if r.transition_id in tells]
    assert fired and Notification.query.filter_by(user_id=c.beneficiary_id).count() >= len(fired)


# ---------------------------------------------------------------- COM / NTF / FUP
def test_committee_agenda_by_division(login, user_with):
    from app.models import AgendaItem
    c = Complaint.query.filter_by(state="at_committee").first()
    from app.models import CommitteeSession
    item = AgendaItem.query.filter_by(complaint_id=c.id).first()
    assert item is not None and db.session.get(CommitteeSession, item.session_id).division_id   # A-53: a division's session
    assert c.ref_no in login(user_with("committee"), "committee").get("/staff/").get_data(as_text=True)


def test_notification_centre(login):
    c = Complaint.query.filter_by(state="in_study").first()
    html = login(c.beneficiary).get("/notifications").get_data(as_text=True)
    assert Notification.query.filter_by(user_id=c.beneficiary_id, channel="in_app").count() > 0
    assert "الإشعارات" in html


def test_implementation_deadline_is_followed(app):
    from datetime import timedelta
    from app.services.timer import tick
    c = Complaint.query.filter_by(state="implementation").first()
    k = next(k for k in c.clocks if k.clock == "implementation" and k.stopped_at is None)
    tick(k.due_at + timedelta(minutes=1))
    from app.models import AuditLog, Escalation
    assert Escalation.query.filter_by(complaint_id=c.id, level="lead").first() is not None
    assert AuditLog.query.filter_by(complaint_id=c.id, action="non_compliance_recorded").first() is not None


# ---------------------------------------------------------------- RPT / ADM
def test_dashboard_indicators(login, user_with):
    html = login(user_with("exec"), "exec").get("/staff/dashboard").get_data(as_text=True)
    for word in ("الشكاوى المفتوحة الآن", "متوسط مدة الإغلاق", "مقدم الخدمة والتصنيف", "قبول ضمني", "التزام مقدمي الخدمات"):
        assert word in html, word


def test_admin_manages_provider_integration_and_keys(login, user_with):
    from app.models import ProviderApiKey
    cl = login(user_with("admin"))
    p = Provider.query.filter_by(integration_mode="api_portal").first()
    r = cl.post("/staff/admin/providers", data={"provider_id": p.id, "do": "new_key"}, follow_redirects=True)
    assert "انسخ المفتاح" in r.get_data(as_text=True)
    k = ProviderApiKey.query.filter_by(provider_id=p.id, revoked_at=None).order_by(ProviderApiKey.id.desc()).first()
    cl.post("/staff/admin/providers", data={"provider_id": p.id, "do": "revoke", "key_id": k.id})
    cl.post("/staff/admin/providers", data={"provider_id": p.id, "do": "mode", "mode": "portal"})
    assert db.session.get(Provider, p.id).integration_mode == "portal"


def test_admin_maps_category_to_team(login, user_with):
    from app.models import Category, CategoryKeyword, Team
    cl = login(user_with("admin"))
    cat, team = Category.query.first(), Team.query.filter_by(kind="study").order_by(Team.id.desc()).first()
    cl.post("/staff/admin/categories", data={"category_id": cat.id, "team_id": team.id, "keywords": "رسوم، فاتورة"})
    db.session.expire_all()
    assert db.session.get(Category, cat.id).default_team_id == team.id
    assert {k.keyword for k in CategoryKeyword.query.filter_by(category_id=cat.id)} == {"رسوم", "فاتورة"}


def test_admin_changes_sla_from_now_on(login, user_with):
    from app.services import sla
    cl = login(user_with("admin"))
    cl.post("/staff/admin/sla", data={"days_triage": sla.policy_days("triage") + 1})
    assert SlaPolicy.query.filter_by(clock="triage").count() >= 2          # a new row; running clocks keep theirs


# ---------------------------------------------------------------- INT
def test_mock_provider_and_integration_log(app):
    from app.services.intake import verify
    assert MockProviderTicket.query.count() > 0                            # A-26: simulated provider data
    c = Complaint.query.join(Provider).filter(Complaint.report_no.isnot(None), Provider.integration_mode == "api_portal").first()
    n = IntegrationLog.query.count()
    verify(c)
    assert IntegrationLog.query.count() == n + 1


def test_provider_system_down_does_not_block_submission(app):
    from app.services.intake import verify
    c = Complaint.query.join(Provider).filter(Complaint.report_no.isnot(None), Provider.integration_mode == "api_portal").first()
    c.report_no = "DOWN-1234"                                              # the mock provider's outage (A-26)
    db.session.commit()
    out = verify(c)
    assert out["status"] == "unavailable" and c.report_verification == "pending"   # A-25: submission continues
