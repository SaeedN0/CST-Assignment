"""UI checks against the built prototype (docs/04-wireframes/*.html)."""
import html
import json
import re
import subprocess
from pathlib import Path

import pytest

from conftest import PROTO, ROOT

BTN = re.compile(r'<(a|button|label)\b[^>]*class="[^"]*\bbtn\b[^"]*"[^>]*>(.*?)</\1>', re.S)


def norm(s):
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def page(sc):
    return (PROTO / sc["file"]).read_text(encoding="utf-8")


def body(sc):
    t = page(sc)
    t = re.sub(r'<div class="proto-bar".*?</div>', "", t, flags=re.S)   # prototype chrome is not UI
    return t


def buttons(sc):
    return [norm(b[1]) for b in BTN.findall(body(sc))]


def labels(v):
    return v if isinstance(v, list) else [v]


def label_index(m):
    """label -> set(action) over all screens (for detecting actions shown where not allowed)."""
    idx = {}
    for sc in m.screens.values():
        for a, v in (sc.get("actions") or {}).items():
            for lb in labels(v):
                if not lb.startswith("text:"):
                    idx.setdefault(lb, set()).add(a)
    return idx


def match(b, lb):
    """'=label' is an exact match, otherwise the label is a prefix of the button text."""
    return b == lb[1:] if lb.startswith("=") else b.startswith(lb)


def found(sc, lb):
    if lb.startswith("text:"):
        return lb[5:] in norm(body(sc))
    return any(match(b, lb) for b in buttons(sc))


def screen_allowed(m, sc):
    return {a for s in sc.get("states", []) for a in m.actions_for(sc["role"], s)}


@pytest.mark.check(id="U-01", angle="ui", severity="major", title="model screens match the built prototype")
def test_screens_exist(m):
    built = {p.name for p in PROTO.glob("*.html")} - {"index.html"}
    modelled = {sc["file"] for sc in m.screens.values()}
    assert not (modelled - built), f"in model but not built: {modelled - built}"
    assert not (built - modelled), f"built but not in model: {built - modelled}"


@pytest.mark.check(id="U-02", angle="ui", severity="major", title="every action mapped to a screen is visible on it")
def test_actions_on_screen(m):
    bad = [f"{sid}:{a}" for sid, sc in m.screens.items() for a, v in (sc.get("actions") or {}).items()
           if not any(found(sc, lb) for lb in labels(v))]
    bad += [f"{sid}:{a} (locked)" for sid, sc in m.screens.items() for a, v in (sc.get("locked") or {}).items()
            if not any(found(sc, lb) for lb in labels(v))]
    assert not bad, f"mapped but not found in the page: {bad}"


@pytest.mark.check(id="U-03", angle="ui", severity="critical",
                   title="no screen offers an action the role may not do in that state")
def test_no_disallowed_action(m):
    idx = label_index(m)
    bad = []
    for sid, sc in m.screens.items():
        allowed = screen_allowed(m, sc)
        locked = set((sc.get("locked") or {}))
        for b in buttons(sc):
            hits = [lb for lb in idx if match(b, lb)]
            if not hits:
                continue
            acts = idx[max(hits, key=len)]
            if not (acts & allowed) and not (acts & locked):
                bad.append(f"{sid} '{b}' -> {sorted(acts)} not allowed for {sc['role']} in {sc.get('states')}")
        for a in (sc.get("actions") or {}):
            if a not in allowed:
                bad.append(f"{sid}: '{a}' mapped as enabled but not allowed for {sc['role']} in {sc.get('states')}")
    assert not bad, "; ".join(bad)


@pytest.mark.check(id="U-04", angle="ui", severity="major",
                   title="every allowed human action appears enabled on at least one screen")
def test_every_action_has_screen(m):
    have = {(sc["role"], a) for sc in m.screens.values() for a in (sc.get("actions") or {})}
    guarded = {t.action for t in m.transitions if t.guard or t.limit} | {a["action"] for a in m.actions if a.get("limit")}
    have |= {(sc["role"], a) for sc in m.screens.values() for a in (sc.get("locked") or {}) if a in guarded}
    need = set()
    for t in m.transitions:
        if t.trigger == "action" and t.actor in ("beneficiary", "provider", "triage", "lead", "researcher", "dept", "committee", "delegate", "manager"):
            need.add((t.actor, t.action))
    for a in m.actions:
        if a["actor"] not in ("ai", "system") and not a.get("no_ui"):
            need.add((a["actor"], a["action"]))
    missing = sorted(need - have)
    assert not missing, f"allowed but no screen offers it: {missing}"


@pytest.mark.check(id="U-05", angle="ui", severity="minor", title="locked actions are disallowed or guarded")
def test_locked_consistent(m):
    bad = []
    for sid, sc in m.screens.items():
        allowed = screen_allowed(m, sc)
        for a in (sc.get("locked") or {}):
            guarded = any(t.guard or t.limit for t in m.transitions if t.action == a) or \
                any(x.get("limit") for x in m.actions if x["action"] == a)
            if a in allowed and not guarded:
                bad.append(f"{sid}:{a}")
    assert not bad, f"shown as locked but always allowed: {bad}"


@pytest.mark.check(id="U-06", angle="ui", severity="major", title="internal links resolve")
def test_links(m):
    bad, placeholders = [], 0
    for p in sorted(PROTO.glob("*.html")):
        for href in re.findall(r'href="([^"]+)"', p.read_text(encoding="utf-8")):
            if href == "#":
                placeholders += 1
                continue
            if href.startswith(("http", "mailto:", "#")):
                continue
            target = (p.parent / href.split("#")[0]).resolve()
            if not target.exists():
                bad.append(f"{p.name} -> {href}")
    print(f"placeholder links (#): {placeholders}")
    assert not bad, f"broken links: {bad}"


@pytest.mark.check(id="U-07", angle="ui", severity="critical",
                   title="PII and internal free text never appear on provider/department screens, and masking is shown")
def test_masking_on_screens(m):
    leaks, unmarked = [], []
    for sid, sc in m.screens.items():
        if sc["role"] not in ("provider", "dept"):
            continue
        t = norm(body(sc))
        for pii in m.raw.get("pii_samples", []) + m.raw.get("internal_text_samples", []):   # A-11, A-38, A-47
            if pii.lower() in t.lower():
                leaks.append(f"{sid}: '{pii}'")
        if sc.get("states") and sc.get("detail", True) and sid not in ("P-01",) and 'class="masked"' not in body(sc):
            unmarked.append(sid)
    assert not leaks, f"PII on external/department screens: {leaks}"
    assert not unmarked, f"detail screens without the 'masked' notice (P7): {unmarked}"


@pytest.mark.check(id="U-08", angle="ui", severity="major",
                   title="accessibility scan with Playwright (WCAG 2.2 AA rule subset; axe-core when installed)")
def test_accessibility():
    out = subprocess.run(["node", str(ROOT / "tools/review/a11y.js")], capture_output=True, text=True, timeout=600)
    assert out.returncode == 0, out.stderr[-2000:]
    rep = json.loads(out.stdout)
    Path(ROOT / "docs/review/out").mkdir(parents=True, exist_ok=True)
    (ROOT / "docs/review/out/a11y.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    serious = [f"{v['page']}: {v['rule']} ({v['count']}) {v['sample']}" for v in rep["violations"]
               if v["impact"] in ("critical", "serious")]
    assert not serious, "serious accessibility violations: " + "; ".join(serious[:25])


def _lum(hexc):
    hexc = hexc.lstrip("#")
    if len(hexc) == 3:
        hexc = "".join(c * 2 for c in hexc)
    rgb = [int(hexc[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def tokens():
    css = (PROTO / "assets" / "cms.css").read_text(encoding="utf-8")
    return dict(re.findall(r"(--[\w-]+):\s*(#[0-9A-Fa-f]{3,6})\b", css)), css


@pytest.mark.check(id="U-09", angle="ui", severity="major", title="token contrast (cms.css) meets WCAG AA")
def test_token_contrast():
    tok, css = tokens()
    bad = []
    text_tokens = ["--c-primary", "--c-primary-strong", "--c-ink", "--c-ink-2", "--c-muted",
                   "--c-success", "--c-warning", "--c-danger", "--c-info", "--c-accent"]
    for t in text_tokens:
        if t not in tok:
            continue
        r = contrast(tok[t], "#FFFFFF")
        if r < 4.5:
            bad.append(f"{t} {tok[t]} on white {r:.2f}")
        tint = tok.get(t + "-tint")
        if tint and contrast(tok[t], tint) < 4.5:
            bad.append(f"{t} on {t}-tint {contrast(tok[t], tint):.2f}")
    if "--c-border-strong" in tok and contrast(tok["--c-border-strong"], "#FFFFFF") < 3:
        bad.append("--c-border-strong < 3:1 (WCAG 1.4.11)")
    # decorative brand tokens must never be used as a text colour
    for deco in ("--brand-cyan", "--brand-periwinkle"):
        if re.search(r"(?<![-\w])color:\s*var\(" + deco, css):
            bad.append(f"{deco} used as text colour")
    assert not bad, "; ".join(bad)


@pytest.mark.check(id="U-10", angle="ui", severity="minor",
                   title="screen-to-requirement links match the wireframes document (§6)")
def test_matrix_matches_doc(m):
    doc = (ROOT / "docs/04-wireframes.md").read_text(encoding="utf-8")
    sec = doc.split("## 6.")[1].split("## 7.")[0]
    rows = {}
    for line in sec.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 3 and re.match(r"^[A-Z]-\d", cells[0]):
            ids = []
            for tok_ in re.split(r",\s*", cells[2]):
                mm = re.match(r"([A-Z]+)-(\d+)(?:\.\.(\d+))?", tok_)
                if mm:
                    pre, a, b = mm.group(1), int(mm.group(2)), int(mm.group(3) or mm.group(2))
                    ids += [f"{pre}-{i:02d}" for i in range(a, b + 1)]
                elif re.fullmatch(r"\d+", tok_) and ids:
                    ids.append(ids[-1].split("-")[0] + f"-{int(tok_):02d}")
            for key in re.split(r",\s*", cells[0]):
                rows[key.split(" ")[0]] = set(ids)
    diffs = []
    for sid, sc in m.screens.items():
        doc_ids = rows.get(sid) or rows.get(sid.rstrip("abcd"))
        if doc_ids is None:
            continue
        mine = set(sc.get("reqs", []))
        if mine - doc_ids:
            diffs.append(f"{sid}: model has {sorted(mine - doc_ids)} not in §6")
    assert not diffs, "; ".join(diffs)
