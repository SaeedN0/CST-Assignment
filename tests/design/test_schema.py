"""Design checks: the database schema (docs/design/schema.sql) stays consistent with the
lifecycle model (docs/review/model.yaml) and enforces the rules the design relies on.

Run: .venv/bin/python -m pytest tests/design
"""
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "review"))
import cmsmodel  # noqa: E402

SCHEMA = (ROOT / "docs" / "design" / "schema.sql").read_text(encoding="utf-8")
MODEL = cmsmodel.load()
RAW = MODEL.raw
NOT_ACCOUNTS = {"system", "ai", "public"}          # model roles that are not login accounts


def check_values(table: str, column: str) -> set[str]:
    """Values listed in the CHECK (column IN (...)) constraint of table.column."""
    body = re.search(rf"CREATE TABLE {table} \((.*?)\n\);", SCHEMA, re.S).group(1)
    m = re.search(rf"^\s+{column}\b[^,]*?CHECK \({column} IN \((.*?)\)\)", body, re.S | re.M)
    assert m, f"no CHECK list for {table}.{column}"
    return set(re.findall(r"'([^']+)'", m.group(1)))


@pytest.fixture()
def db():
    con = sqlite3.connect(":memory:")
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(SCHEMA)
    yield con
    con.close()


# ---------------------------------------------------------------------------
# 1. The schema mirrors the model
# ---------------------------------------------------------------------------
def test_schema_loads(db):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"complaints", "audit_log", "domain_events", "sla_clocks", "requests", "decisions"} <= tables


def test_states_match_model():
    assert check_values("complaints", "state") == set(MODEL.states)


def test_roles_match_model():
    assert check_values("user_roles", "role") == set(MODEL.roles) - NOT_ACCOUNTS


def test_events_cover_model():
    model_events = {t.event for t in MODEL.transitions if t.event}
    schema_events = check_values("domain_events", "name")
    assert model_events <= schema_events, model_events - schema_events
    # the only extra events are the SLA engine's own (not state changes)
    assert schema_events - model_events == {"SlaWarned", "SlaBreached", "EscalationRaised"}


def test_clocks_match_model():
    model_clocks = {s.sla["clock"] for s in MODEL.states.values() if s.sla and "clock" in s.sla}
    for col_table in ("sla_clocks", "sla_policies"):
        assert check_values(col_table, "clock") == model_clocks | {"request"}   # + per-request clock (A-40)


def test_closure_reasons_match_model():
    model_reasons = {t.raw["reason"] for t in MODEL.transitions if t.dst == "closed" and t.raw.get("reason")}
    assert check_values("complaints", "closure_reason") == model_reasons


def test_complexities_match_model():
    by_cx = RAW["states"]["in_study"]["sla"]["days_by_complexity"]
    assert check_values("complaints", "complexity") == set(by_cx)


def test_report_verification_matches_model():
    assert check_values("complaints", "report_verification") == set(RAW["attributes"]["report_verification"]["values"])


def test_provider_view_has_no_personal_data(db):
    """A-11 / A-47 at the data layer: the provider view exposes none of the masked fields."""
    cols = {r[1] for r in db.execute("PRAGMA table_info(v_provider_complaints)")}
    forbidden = {"beneficiary_id", "address_city", "address_district", "explanation",
                 "id_number", "email", "mobile", "full_name", "report_opened_on_claimed"}
    assert not cols & forbidden, cols & forbidden
    masked = set(RAW["field_access"]["provider"]["masked"])
    assert {"beneficiary_name", "national_id", "address", "contact", "rejection_explanation"} <= masked


# ---------------------------------------------------------------------------
# 2. Integrity rules enforced by the database (defence in depth behind the app)
# ---------------------------------------------------------------------------
def seed(db):
    db.executescript("""
        INSERT INTO teams (id, name, kind) VALUES (1, 'الفوترة والأسعار', 'study'), (2, 'الترخيص والالتزام', 'internal_dept');
        INSERT INTO providers (id, name, sector, integration_mode) VALUES (1, 'مدى للاتصالات', 'telecom', 'api_portal');
        INSERT INTO users (id, kind, full_name, mobile) VALUES (1, 'beneficiary', 'أحمد الشهري', '0551284821');
        INSERT INTO users (id, kind, full_name, email, team_id) VALUES
            (2, 'staff', 'نورة الدوسري', 'n@cms.example', NULL),
            (3, 'staff', 'خالد العتيبي', 'k@cms.example', 1),
            (4, 'staff', 'سارة القحطاني', 's@cms.example', 1),
            (5, 'staff', 'فهد الزهراني', 'f@cms.example', NULL);
        INSERT INTO users (id, kind, full_name, email, provider_id) VALUES (6, 'provider', 'ريم السبيعي', 'r@mada.example', 1);
        INSERT INTO committee_divisions (id, name, weekdays) VALUES (1, 'الدائرة الأولى', '["sun","tue"]');
        INSERT INTO committee_sessions (id, division_id, held_on) VALUES (1, 1, '2026-11-10');
    """)


def new_complaint(db, state="submitted", ref="CMP-2026-00417"):
    db.execute("""INSERT INTO complaints (id, ref_no, beneficiary_id, provider_id, sector, subject, description,
                  service_number, report_no, report_verification, state)
                  VALUES (1, ?, 1, 1, 'telecom', 'رسوم باقة', 'وصف', '0551284821', 'MD-7781240', 'verified_api', ?)""",
               (ref, state))


def test_audit_log_is_append_only(db):
    seed(db)
    new_complaint(db)
    db.execute("INSERT INTO audit_log (complaint_id, actor_role, action, row_hash) VALUES (1, 'system', 'x', 'h')")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE audit_log SET action = 'y'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM audit_log")


def test_decision_is_final(db):
    seed(db)
    new_complaint(db, state="decision_issued")
    db.execute("""INSERT INTO decisions (complaint_id, decision_type, body, issued_via, issued_by, session_id, implementation_workdays)
                  VALUES (1, 'accept_compensation', 'نص', 'committee', 5, 1, 10)""")
    with pytest.raises(sqlite3.IntegrityError, match="final"):
        db.execute("UPDATE decisions SET body = 'تعديل'")
    db.execute("UPDATE decisions SET sampled_for_review = 1")      # the one allowed later change (FR-COM-08)


def test_separation_of_duties(db):
    """A-42: the approver of a result is never its author."""
    seed(db)
    new_complaint(db, state="pending_approval")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("""INSERT INTO results (complaint_id, author_id, summary, facts, analysis, recommendation,
                      proposed_type, reviewed_by) VALUES (1, 3, 's', 'f', 'a', 'r', 'reject', 3)""")


def test_return_requires_notes(db):
    seed(db)
    new_complaint(db, state="pending_approval")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("""INSERT INTO results (complaint_id, author_id, summary, facts, analysis, recommendation,
                      proposed_type, status, reviewed_by) VALUES (1, 4, 's', 'f', 'a', 'r', 'reject', 'returned', 3)""")


def test_internal_note_cannot_be_shared(db):
    seed(db)
    new_complaint(db)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO messages (complaint_id, author_id, kind, visibility, body) VALUES (1, 4, 'internal_note', 'all', 'x')")


def test_attachment_limits(db):
    seed(db)
    new_complaint(db)
    with pytest.raises(sqlite3.IntegrityError):     # A-12: 5MB
        db.execute("""INSERT INTO attachments (complaint_id, source, original_name, stored_name, mime_type, size_bytes, sha256, visibility)
                      VALUES (1, 'beneficiary', 'invoice-sep-2026-scan.pdf', 'a1', 'application/pdf', 8808038, 'h', 'all')""")
    with pytest.raises(sqlite3.IntegrityError):     # type whitelist
        db.execute("""INSERT INTO attachments (complaint_id, source, original_name, stored_name, mime_type, size_bytes, sha256, visibility)
                      VALUES (1, 'beneficiary', 'x.exe', 'a2', 'application/x-msdownload', 10, 'h', 'all')""")


def test_closed_needs_reason_and_draft_has_no_ref(db):
    seed(db)
    with pytest.raises(sqlite3.IntegrityError):
        new_complaint(db, state="closed")
    with pytest.raises(sqlite3.IntegrityError):
        new_complaint(db, state="triage", ref=None)


def test_provider_user_needs_provider(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO users (kind, full_name) VALUES ('provider', 'x')")


# ---------------------------------------------------------------------------
# 3. Ahmed's journey replayed through the reference state machine onto the schema
# ---------------------------------------------------------------------------
GUARDS = {  # just enough context to pick Ahmed's branch at each partition
    "report_eligible": lambda c: True, "has_request_text": lambda c: True,
    "routing_referral": lambda c: True, "routing_direct": lambda c: False,
    "structured_response": lambda c: True, "reject_reasons": lambda c: True,
    "researcher_available": lambda c: True, "request_valid": lambda c: True,
    "last_open_request": lambda c: c["open"] == 0, "other_requests_open": lambda c: c["open"] > 0,
    "result_ready": lambda c: c["open"] == 0,          # Ahmed was referred first, so the provider was heard (A-56)
    "withdraw_reason": lambda c: True,
    "committee_required": lambda c: True, "delegable": lambda c: False,      # violation referral -> committee
    "decision_complete": lambda c: True, "requires_action": lambda c: True, "no_action": lambda c: False,
    "all_evidence_accepted": lambda c: True,
}


def row_hash(prev: str | None, payload: dict) -> str:
    return hashlib.sha256(((prev or "") + json.dumps(payload, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()


def test_journey_persists_with_audit_and_events(db):
    seed(db)
    db.execute("""INSERT INTO complaints (id, beneficiary_id, provider_id, sector, subject, description,
                  service_number, report_no, report_verification, state)
                  VALUES (1, 1, 1, 'telecom', 'رسوم باقة', 'وصف', '0551284821', 'MD-7781240', 'verified_api', 'draft')""")
    sm = cmsmodel.StateMachine(MODEL, {k: v for k, v in GUARDS.items()})
    by_id = {t.id: t for t in MODEL.transitions}
    open_requests, state, prev = 0, "draft", None
    for tid in RAW["journey"]["main"]:
        t = by_id[tid]
        if tid in ("T16", "T16s"):
            open_requests += 1
        if t.event == "InfoReceived":
            open_requests -= 1
        out = sm.fire(state, t.action, t.actor, {"open": open_requests})
        assert out["transition"] == tid, (tid, out["transition"])
        # one transaction: state change + audit row + domain event + consumer deliveries (NFR-10)
        with db:
            params = {"state": out["to"], "id": 1}
            sets = "state = :state, version = version + 1"
            if tid == "T01":
                sets += ", ref_no = 'CMP-2026-00417', submitted_at = CURRENT_TIMESTAMP"
            if out["to"] == "closed":
                sets += ", closure_reason = :reason, closed_at = CURRENT_TIMESTAMP"
                params["reason"] = t.raw["reason"]
            db.execute(f"UPDATE complaints SET {sets} WHERE id = :id", params)
            payload = {"t": tid, "from": out["from"], "to": out["to"]}
            h = row_hash(prev, payload)
            db.execute("""INSERT INTO audit_log (complaint_id, actor_role, action, transition_id, from_state, to_state, prev_hash, row_hash)
                          VALUES (1, ?, ?, ?, ?, ?, ?, ?)""", (t.actor, t.action, tid, out["from"], out["to"], prev, h))
            cur = db.execute("INSERT INTO domain_events (complaint_id, name, payload) VALUES (1, ?, ?)",
                             (out["event"], json.dumps(payload)))
            for consumer in ("notifications", "provider_adapter", "analytics"):
                db.execute("INSERT INTO event_deliveries (event_id, consumer) VALUES (?, ?)", (cur.lastrowid, consumer))
        state, prev = out["to"], h

    n = len(RAW["journey"]["main"])
    assert db.execute("SELECT state, closure_reason, version FROM complaints").fetchone() == ("closed", "implemented", n + 1)
    assert db.execute("SELECT count(*) FROM audit_log").fetchone()[0] == n
    assert db.execute("SELECT count(*) FROM domain_events").fetchone()[0] == n
    # the hash chain verifies end to end
    p = None
    for tid, frm, to, ph, rh in db.execute("SELECT transition_id, from_state, to_state, prev_hash, row_hash FROM audit_log ORDER BY id"):
        assert ph == p and rh == row_hash(p, {"t": tid, "from": frm, "to": to})
        p = rh
