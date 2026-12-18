"""Simulated Nafath identity provider (A-10, A-26): returns the name registered for an ID, like the real service.

Known demo IDs return fixed names; any other valid ID gets a deterministic fictional name, so the same ID
always returns the same person. Nothing leaves the system.
"""
import hashlib

KNOWN = {"1087654321": "أحمد محمد الشهري"}
FIRST = ["محمد", "عبدالله", "فهد", "سارة", "نورة", "خالد", "ريم", "سلطان", "هند", "يوسف", "لمى", "تركي"]
FAMILY = ["العتيبي", "القحطاني", "الحربي", "الدوسري", "الزهراني", "الغامدي", "المطيري", "الشمري", "السبيعي", "العنزي"]


def lookup(national_id: str) -> dict:
    if national_id in KNOWN:
        name = KNOWN[national_id]
    else:
        h = int(hashlib.sha256(national_id.encode()).hexdigest(), 16)
        name = f"{FIRST[h % len(FIRST)]} {FIRST[(h // 7) % len(FIRST)]} {FAMILY[(h // 101) % len(FAMILY)]}"
    return {"national_id": national_id, "full_name": name,
            "beneficiary_type": "citizen" if national_id[0] == "1" else "resident"}
