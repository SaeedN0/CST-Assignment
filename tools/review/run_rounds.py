"""One round of the review loop: run all checks on the current model, snapshot it, and log the result.

    python3 tools/review/run_rounds.py --round 1 --note "baseline: SRS v0.4 as written"

Writes docs/review/rounds/model-r<N>.yaml (snapshot), round-<N>.json (per-check results)
and regenerates docs/review/rounds/log.md (one table row per round + failing checks).
The loop stops when no critical check fails, or after 5 rounds.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUNDS = ROOT / "docs" / "review" / "rounds"
MODEL = ROOT / "docs" / "review" / "model.yaml"
PY = ROOT / ".venv" / "bin" / "python"


def run(n, note):
    ROUNDS.mkdir(parents=True, exist_ok=True)
    snap = ROUNDS / f"model-r{n}.yaml"
    shutil.copyfile(MODEL, snap)
    rep = ROUNDS / f"round-{n}.json"
    env = {**os.environ, "CMS_MODEL": str(snap), "REVIEW_REPORT": str(rep)}
    py = str(PY) if PY.exists() else sys.executable
    subprocess.run([py, "-m", "pytest", "tests/review", "-q", "-p", "no:cacheprovider"], cwd=ROOT, env=env)
    data = json.loads(rep.read_text(encoding="utf-8"))
    data["round"], data["note"] = n, note
    rep.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    write_log()


def write_log():
    rows, details = [], []
    for f in sorted(ROUNDS.glob("round-*.json"), key=lambda p: int(p.stem.split("-")[1])):
        d = json.loads(f.read_text(encoding="utf-8"))
        res = d["results"]
        # collapse parametrised tests to one result per check id (fail if any instance fails)
        by = {}
        for r in res:
            prev = by.get(r["id"])
            if prev is None or r["outcome"] == "failed":
                by[r["id"]] = r
        fails = [r for r in by.values() if r["outcome"] == "failed"]
        sev = Counter(r["severity"] for r in fails)
        rows.append(f"| {d['round']} | {d['note']} | {len(by)} | {sum(1 for r in by.values() if r['outcome'] == 'passed')} | "
                    f"{sev.get('critical', 0)} | {sev.get('major', 0)} | {sev.get('minor', 0)} |")
        details.append(f"\n### الجولة {d['round']}: {d['note']}\n")
        if not fails:
            details.append("كل الفحوصات ناجحة.\n")
        for r in sorted(fails, key=lambda r: ("critical", "major", "minor").index(r["severity"])):
            msg = r["message"].replace("|", "/").replace("\n", " ")[:300]
            details.append(f"- **{r['id']}** ({r['severity']}, {r['angle']}) {r['title']}: `{msg}`")
    out = ["# سجل جولات حلقة الفحص (مولّد آلياً)", "",
           "> يولّده `tools/review/run_rounds.py`. كل جولة: لقطة من النموذج `model-rN.yaml` ونتيجة كل فحص `round-N.json`.", "",
           "| الجولة | ما تغيّر | الفحوصات | ناجحة | حرجة فاشلة | رئيسية فاشلة | ثانوية فاشلة |",
           "|---|---|---|---|---|---|---|", *rows, "", "## الفحوصات الفاشلة في كل جولة", *details, ""]
    (ROUNDS / "log.md").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--note", required=True)
    a = ap.parse_args()
    run(a.round, a.note)
