"""Shared fixtures for the system-review checks.

Every check is tagged with @pytest.mark.check(id, angle, severity, title). The session writes a
JSON report (path from REVIEW_REPORT) so tools/review/run_rounds.py can log each loop round.
Run against another model with CMS_MODEL=path/to/model.yaml.
"""
import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "review"))

import cmsmodel  # noqa: E402
import simulate  # noqa: E402,F401

PROTO = ROOT / "docs" / "04-wireframes"
SRS = ROOT / "docs" / "01-SRS.md"
_results = []


def pytest_configure(config):
    config.addinivalue_line("markers", "check(id, angle, severity, title): review check metadata")


@pytest.fixture(scope="session")
def m():
    model = cmsmodel.load()
    errs = cmsmodel.validate(model)
    assert not errs, "model schema errors: " + "; ".join(errs)
    return model


@pytest.fixture(scope="session")
def srs_text():
    return SRS.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def srs_requirements(srs_text):
    """FR id -> priority parsed from the SRS tables."""
    return {mm.group(1): mm.group(2) for mm in re.finditer(r"^\| (FR-[A-Z]+-\d+) \|.*\| ([MSC]) \|$", srs_text, re.M)}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    mark = item.get_closest_marker("check")
    if mark is None or rep.when not in ("call", "setup"):
        return
    if rep.when == "setup" and rep.passed:
        return
    meta = mark.kwargs
    msg = ""
    if rep.failed:
        msg = str(rep.longrepr.reprcrash.message) if hasattr(rep.longrepr, "reprcrash") else str(rep.longrepr)
    elif rep.skipped:
        msg = str(rep.longrepr[2]) if isinstance(rep.longrepr, tuple) else ""
    _results.append({
        "id": meta["id"], "angle": meta["angle"], "severity": meta["severity"], "title": meta["title"],
        "test": item.nodeid, "outcome": rep.outcome, "message": msg[:2000],
    })


def pytest_sessionfinish(session, exitstatus):
    out = os.environ.get("REVIEW_REPORT")
    if out:
        Path(out).write_text(json.dumps({"model": str(cmsmodel.model_path()), "results": _results},
                                        ensure_ascii=False, indent=1), encoding="utf-8")
