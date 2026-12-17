"""Machine suggestions: read-only by construction (A-18, A-48, 05-design D-10).

This module computes; it never writes, transitions or reassigns. The services store the
suggestion and a human approves, modifies or dismisses it.
"""
from dataclasses import dataclass


@dataclass
class Classification:
    category_id: int
    team_id: int | None
    matched: list[str]


def classify(text: str, rules: list[tuple[int, int | None, list[str]]]) -> Classification | None:
    """rules = [(category_id, default_team_id, [keywords...])]. Highest number of matches wins."""
    text_n = text.replace("ـ", "")
    best = None
    for cat, team, words in rules:
        hits = [w for w in words if w and w in text_n]
        if hits and (best is None or len(hits) > len(best.matched)):
            best = Classification(cat, team, hits)
    return best


@dataclass
class Reassignment:
    user_id: int
    summary: str
    reason: str
    draft_message: str


def suggest_reassignment(ref: str, state_label: str, overdue_days: int,
                         candidates: list[tuple[int, str, int]]) -> Reassignment | None:
    """candidates = [(user_id, name, open_cases)] of available people. Picks the least loaded."""
    if not candidates:
        return None
    uid, name, load = min(candidates, key=lambda c: c[2])
    return Reassignment(
        user_id=uid,
        summary=f"الشكوى {ref} في حالة \"{state_label}\" متأخرة {overdue_days} يوم عمل.",
        reason=f"{name} الأقل عبئاً ({load} شكاوى مفتوحة) ومتاح.",
        draft_message=f"نأمل متابعة الشكوى {ref} بشكل عاجل لتجاوزها المهلة.")
