"""Generate the Test Cases catalogue, the requirement traceability matrix and the results summary from a real
pytest run, so docs/07-testing.md never disagrees with what the tests do.

  .venv/bin/python tools/testing/report.py      -> docs/testing/test-cases.md, docs/testing/results.json
"""
import ast
import json
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "conformance"))
LEVELS = [("review", "النموذج (Model checks)"), ("design", "قاعدة البيانات (DDL)"), ("unit", "الوحدة (Unit)"),
          ("integration", "التكامل (Integration)"), ("conformance", "المطابقة (Conformance)")]


def run_pytest():
    xml = Path(tempfile.mkdtemp()) / "junit.xml"
    subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no",
                    f"--junitxml={xml}", "tests"], cwd=ROOT)
    subprocess.run(["git", "checkout", "-q", "docs/review/out/a11y.json"], cwd=ROOT)   # the a11y check rewrites it
    cases = []
    for tc in ET.parse(xml).getroot().iter("testcase"):
        status = "fail" if tc.find("failure") is not None or tc.find("error") is not None else \
            "skip" if tc.find("skipped") is not None else "pass"
        mod = tc.get("classname")                                   # tests.integration.test_x
        cases.append(dict(file=mod.replace(".", "/") + ".py", name=tc.get("name"), status=status,
                          time=float(tc.get("time") or 0)))
    return cases


def docstrings():
    out = {}
    for p in (ROOT / "tests").rglob("test_*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                doc = ast.get_docstring(n) or ""
                check = next((kw for d in n.decorator_list for kw in getattr(d, "keywords", []) if kw.arg == "id"), None)
                title = next((kw.value.value for d in n.decorator_list for kw in getattr(d, "keywords", [])
                              if kw.arg == "title"), "")
                out[(str(p.relative_to(ROOT)), n.name)] = dict(doc=(doc.splitlines() or [""])[0] or title,
                                                               check=check.value.value if check else None)
    return out


def main():
    cases = run_pytest()
    docs = docstrings()
    from test_requirements import TRACE, srs_requirements          # noqa: E402
    import yaml
    model = yaml.safe_load((ROOT / "docs/review/model.yaml").read_text(encoding="utf-8"))

    # group parametrized cases under their function
    fn = defaultdict(lambda: dict(n=0, passed=0, failed=0, skipped=0, params=[]))
    for c in cases:
        base = c["name"].split("[")[0]
        g = fn[(c["file"], base)]
        g["n"] += 1
        g[{"pass": "passed", "fail": "failed", "skip": "skipped"}[c["status"]]] += 1
        if "[" in c["name"]:
            g["params"].append(c["name"][len(base) + 1:-1])

    # requirement -> test functions
    req_tests = defaultdict(list)
    for fr, nodes in TRACE.items():
        for node in nodes:
            path, name = node.split("::")
            req_tests[fr].append(("tests/" + path, name))
    for fr, m in (model.get("requirements") or {}).items():
        if m.get("transitions") or m.get("actions"):
            req_tests[fr].append(("tests/conformance/test_model_conformance.py", "test_actor_can_fire_through_the_ui"
                                  if m.get("transitions") else "test_in_state_action_is_offered"))
    test_reqs = defaultdict(set)
    for fr, lst in req_tests.items():
        for k in lst:
            test_reqs[k].add(fr)

    lines = ["# حالات الاختبار ومصفوفة التتبع (مولّدة)", "",
             "> مولّد بـ `.venv/bin/python tools/testing/report.py` من تشغيل فعلي لـ pytest. لا يُعدّل يدوياً.", ""]
    total = dict(n=len(cases), passed=sum(c["status"] == "pass" for c in cases),
                 failed=sum(c["status"] == "fail" for c in cases), skipped=sum(c["status"] == "skip" for c in cases))
    lines += ["## 1. الملخص", "", "| المستوى | دوال الاختبار | الحالات المنفّذة | ناجحة | فاشلة | متجاوزة |", "|---|---|---|---|---|---|"]
    summary = {}
    for lvl, label in LEVELS:
        keys = [k for k in fn if k[0].startswith(f"tests/{lvl}/")]
        s = dict(functions=len(keys), cases=sum(fn[k]["n"] for k in keys), passed=sum(fn[k]["passed"] for k in keys),
                 failed=sum(fn[k]["failed"] for k in keys), skipped=sum(fn[k]["skipped"] for k in keys))
        summary[lvl] = s
        lines.append(f"| {label} | {s['functions']} | {s['cases']} | {s['passed']} | {s['failed']} | {s['skipped']} |")
    lines.append(f"| **المجموع** | **{len(fn)}** | **{total['n']}** | **{total['passed']}** | **{total['failed']}** | **{total['skipped']}** |")

    lines += ["", "## 2. حالات الاختبار (Test Cases)", "",
              "كل صف دالة اختبار، والدوال المعمّمة (parametrized) تُنفَّذ لكل حالة من النموذج. العمود \"المتطلبات\" من مصفوفة التتبع.", ""]
    tc_id = {}
    n = 0
    for lvl, label in LEVELS:
        keys = sorted(k for k in fn if k[0].startswith(f"tests/{lvl}/"))
        if not keys:
            continue
        lines += [f"### {label}", "", "| المعرّف | الاختبار | ماذا يتحقق | المتطلبات | الحالات | النتيجة |", "|---|---|---|---|---|---|"]
        for k in keys:
            n += 1
            tid = f"TC-{n:03d}"
            tc_id[k] = tid
            g, d = fn[k], docs.get(k, {})
            what = (d.get("check") + ": " if d.get("check") else "") + (d.get("doc") or "")
            reqs = "، ".join(sorted(test_reqs.get(k, []))) or "—"
            res = "✅ ناجح" if g["failed"] == 0 and g["passed"] else ("⏭️ متجاوز" if g["failed"] == 0 else "❌ فاشل")
            lines.append(f"| {tid} | `{Path(k[0]).name}::{k[1]}` | {what.replace('|', '/')} | {reqs} | {g['n']} | {res} |")
        lines.append("")

    lines += ["## 3. مصفوفة التتبع: المتطلب ← حالات الاختبار", "", "| المتطلب | الأولوية | حالات الاختبار | النتيجة |", "|---|---|---|---|"]
    trace_rows = []
    for fr, prio in srs_requirements():
        ids = sorted({tc_id.get(k, "?") for k in req_tests.get(fr, [])})
        ok = all(fn[k]["failed"] == 0 for k in req_tests.get(fr, []) if k in fn)
        status = "—" if not ids else ("✅" if ok else "❌")
        trace_rows.append(dict(fr=fr, priority=prio, tests=ids, ok=bool(ids) and ok))
        lines.append(f"| {fr} | {prio} | {'، '.join(ids) or ('غير مختبر (إضافي C)' if prio == 'C' else 'غير مختبر')} | {status} |")
    covered = sum(1 for r in trace_rows if r["tests"])
    lines += ["", f"**التغطية:** {covered} من {len(trace_rows)} متطلباً لها اختبار، وكل متطلبات M وS مغطاة "
              "(يفرضها `test_every_requirement_is_traced`)."]

    out = ROOT / "docs/testing"
    out.mkdir(parents=True, exist_ok=True)
    (out / "test-cases.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "results.json").write_text(json.dumps(dict(total=total, levels=summary, requirements_covered=covered,
                                                      requirements=len(trace_rows)), ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(total), f"requirements {covered}/{len(trace_rows)}")


if __name__ == "__main__":
    main()
