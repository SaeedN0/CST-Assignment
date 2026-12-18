"""Mutation check (Phase 4): plant realistic bugs one at a time in a copy of the repo, run the system's tests,
and report which bug each test layer catches. A mutant that no test catches is a gap in the test suite.

M01..M19 are the external review's mutants (all 19 were re-planted against the current code);
M20..M23 re-plant the defects it found (BUG-01, BUG-02, BUG-03, BUG-05), so a regression is caught.
Usage: python3 tools/testing/mutate.py [M01 M07 ...]  -> docs/testing/mutation.json and a table on stdout.
The model checks (tests/review) are not run: they read the model, not the code.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUITES = ["tests/unit", "tests/integration", "tests/conformance", "tests/design"]
MUTANTS = {
    "M01": ("the team lead approves a result he wrote (no separation of duties)",
            [("app/domain/guards.py", 'c.actor_role == "lead" and c.actor_id != c.result_author_id and', 'c.actor_role == "lead" and', True)]),
    "M02": ("a transition is applied without its audit row",
            [("app/services/transitions.py", "    audit(c.id, user.id if user else None, role, t.action, transition=t.id,",
              "    0 and audit(c.id, user.id if user else None, role, t.action, transition=t.id,", False)]),
    "M03": ("the beneficiary's national ID is shown to the provider",
            [("app/blueprints/provider.py", "decision=decision, response=full.referral_response,",
              "decision=decision, nid=(full.beneficiary.profile.id_number if full.beneficiary.profile else ''), response=full.referral_response,", False),
             ("app/templates/provider/item.html", "<h1>{{ c.subject }}</h1>", "<h1>{{ c.subject }} {{ nid }}</h1>", False)]),
    "M04": ("the address is added to the provider view and the API",
            [("docs/design/schema.sql", "c.billed_amount, c.expected_amount, c.billing_period,\n       e.verdict",
              "c.billed_amount, c.expected_amount, c.billing_period, c.address_district,\n       e.verdict", False),
             ("app/blueprints/api.py", '"expected_amount", "billing_period",', '"expected_amount", "billing_period", "address_district",', False)]),
    "M05": ("a provider sees other providers' complaints",
            [("app/services/access.py", "return q.filter(Complaint.provider_id == user.provider_id, Complaint.state.in_(states),",
              "return q.filter(Complaint.state.in_(states),", False)]),
    "M06": ("timeout transitions never fire",
            [("app/services/timer.py", 'if spec.get("type") == "transition":', "if False:", False)]),
    "M07": ("in-state actions skip the role/state check",
            [("app/services/actions.py", "    if not _allowed(c, action, role):", "    if False:", False)]),
    "M08": ("loop limits are not enforced",
            [("app/domain/state_machine.py", 'if (counters or {}).get(col, 0) >= t.limit["max"]:', "if False:", False)]),
    "M09": ("a delegate decides a case he wrote or approved",
            [("app/domain/guards.py", "            and c.actor_id not in (c.result_author_id, c.result_approver_id))", "            )", False)]),
    "M10": ("a researcher sees every complaint",
            [("app/services/access.py", "q.filter(Complaint.researcher_id == user.id, Complaint.state.in_(states))", "q.filter(Complaint.state.in_(states))", False)]),
    "M11": ("'implemented' closure without accepted evidence",
            [("app/domain/guards.py", 'return bool(c.decision_actions) and all(a["status"] == "accepted" for a in c.decision_actions)', "return True", False)]),
    "M12": ("'non-compliance' closure always allowed",
            [("app/domain/guards.py", '    return late or any(a.get("reject_count", 0) >= 2 for a in c.decision_actions)', "    return True", False)]),
    "M13": ("the 5-workday rule after the provider report is dropped",
            [("app/domain/guards.py", " and c.report_workdays_since_open >= 5", "", False)]),
    "M14": ("no domain event is emitted",
            [("app/services/transitions.py", "    emit(c.id, t.event, payload)\n    return payload", "    return payload", False)]),
    "M15": ("CSRF protection removed",
            [("app/__init__.py", "    csrf.init_app(app)\n", "", False)]),
    "M16": ("department attachment lock removed (A-30)",
            [("app/services/actions.py", '    if a.source == "dept":', "    if False:", False)]),
    "M17": ("triage can refer a sensitive complaint to the provider",
            [("app/domain/guards.py", 'c.complexity in ("simple", "medium") and not c.sensitive', 'c.complexity in ("simple", "medium")', False)]),
    "M18": ("a beneficiary sees every complaint",
            [("app/services/access.py", "return q.filter(Complaint.beneficiary_id == user.id)", "return q", False)]),
    "M19": ("a transition commits half-way (atomicity broken)",
            [("app/services/transitions.py", "        payloads = [_fire_one(c, t, user, role, form, now)]\n        db.session.flush()",
              "        payloads = [_fire_one(c, t, user, role, form, now)]\n        db.session.commit()", False)]),
    "M20": ("BUG-01 again: researcher_available missing from FORM_GUARDS",
            [("app/domain/guards.py", '                         "researcher_available", "withdraw_reason"})', '                         "withdraw_reason"})', False)]),
    "M21": ("BUG-02 again: anyone may answer any open request",
            [("app/services/transitions.py", "    if not ok:\n        raise TransitionError(\"هذا الطلب ليس موجهاً لك\")", "    if False:\n        pass", False)]),
    "M22": ("BUG-03 again: provider scope without the inbox rule",
            [("app/services/access.py", ",\n                        exists().where((InboxItem.complaint_id == Complaint.id) & (InboxItem.provider_id == user.provider_id)))", ")", False)]),
    "M23": ("BUG-05 again: lead-level escalations go straight to the manager",
            [("app/services/timer.py", 'level="lead", recipient_id=uid, created_at=now))', 'level="manager", recipient_id=uid, created_at=now))', False)]),
    "M24": ("round 2: a self-transition does not bump the version (parallel answers strand the case)",
            [("app/services/transitions.py", '    flag_modified(c, "state")', "    pass", False)]),
    "M25": ("round 2: reset-code guesses not counted per account",
            [("app/blueprints/auth.py", "            _fail(user)                                  # counted per account", "            pass  #", False)]),
    "M26": ("round 2: /demo open outside demo mode",
            [("app/blueprints/auth.py", '    if not current_app.config["DEMO_MODE"]:\n        return redirect(url_for("auth.login"))\n    if request.method == "POST":\n        logout_user()',
              '    if request.method == "POST":\n        logout_user()', False)]),
    "M27": ("round 2: a locked account still gets a mobile code",
            [("app/blueprints/auth.py", "        if _locked(user):\n            flash(\"أوقف الدخول مؤقتاً بعد 5 محاولات فاشلة. حاول بعد 15 دقيقة\", \"error\")\n            return render_template(\"auth/mobile.html\", mobile=m), 423",
              "        if False:\n            pass", False)]),
    "M28": ("round 2: the AI-approval button back as a form nested in the triage form",
            [("app/templates/staff/case.html", '<div style="margin-top:var(--s-2)"><button class="btn btn--secondary btn--sm" type="submit" formaction="{{ act_url(\'accept_ai_suggestion\') }}" formnovalidate>',
              '<form method="post" action="{{ act_url(\'accept_ai_suggestion\') }}"><button class="btn btn--secondary btn--sm" type="submit">', False)]),
    "M29": ("round 2: a delegate decision requiring action without actions (500)",
            [("app/domain/guards.py", '            and (t == "settlement" or bool(c.form.get("actions")))', "", False)]),
    "M30": ("round 3 (launch simulation): T05 leaves the completion request open (BUG-41)",
            [("app/services/transitions.py", '        r.status = "no_response"\n\n\ndef h_close_at_triage', '        pass\n\n\ndef h_close_at_triage', False)]),
    "M31": ("round 3: the worklist caps the newest rows before ordering by deadline (BUG-42)",
            [("app/blueprints/staff.py", ".order_by(due.c.due.is_(None), due.c.due, Complaint.id.desc())", ".order_by(Complaint.id.desc())", False)]),
}


# A mutant that cannot change behaviour is "equivalent": no test can catch it, by construction.
EQUIVALENT = {"M05": "after BUG-03 the provider scope also requires the provider's own inbox item, and inbox items are only "
                     "created for the complaint's provider, so dropping the provider filter changes nothing"}


def run(mid):
    desc, patches = MUTANTS[mid]
    work = Path(tempfile.mkdtemp(prefix=f"mut-{mid}-"))
    try:
        shutil.copytree(ROOT, work / "repo", ignore=shutil.ignore_patterns(".venv", "__pycache__", "node_modules", "uploads",
                                                                           "instance", ".git", "*.png", "*.svg"), symlinks=True)
        repo = work / "repo"
        for f, old, new, every in patches:
            p = repo / f
            t = p.read_text(encoding="utf-8")
            if old not in t:
                return mid, desc, "PATCH_FAILED", [f]
            p.write_text(t.replace(old, new) if every else t.replace(old, new, 1), encoding="utf-8")
        t0 = time.time()
        r = subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", "-rf",
                            *SUITES], cwd=repo, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(repo)})
        fails = sorted({l.split(" ")[1].split("[")[0] for l in r.stdout.splitlines() if l.startswith(("FAILED", "ERROR"))})
        verdict = "caught" if r.returncode else ("equivalent" if mid in EQUIVALENT else "NOT CAUGHT")
        return mid, desc, verdict, fails + [f"{time.time() - t0:.0f}s"]
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(ids):
    out = {}
    with ThreadPoolExecutor(4) as ex:
        for mid, desc, verdict, detail in ex.map(run, ids):
            out[mid] = {"bug": desc, "verdict": verdict, "caught_by": detail[:-1] if verdict == "caught" else detail}
            if verdict == "equivalent":
                out[mid]["why"] = EQUIVALENT[mid]
            print(f"{mid} {verdict:12} {desc}", flush=True)
    dest = ROOT / "docs/testing/mutation.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(dest.read_text()) if dest.exists() else {}
    old.update(out)
    dest.write_text(json.dumps(dict(sorted(old.items())), ensure_ascii=False, indent=1), encoding="utf-8")
    missed = [m for m, v in out.items() if v["verdict"] == "NOT CAUGHT"]
    print(f"\n{len(out) - len(missed)}/{len(out)} caught or equivalent" + (f"; not caught: {missed}" if missed else ""))
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or list(MUTANTS)))
