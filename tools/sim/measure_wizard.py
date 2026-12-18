"""Render the 5 wizard steps for Ahmed and count what the beneficiary has to process (docs/11 §6).

    .venv/bin/python tools/sim/measure_wizard.py "$PWD"          # or a worktree of an older commit
"""
import sys, re, html, json, tempfile, os
root = sys.argv[1]; sys.path.insert(0, root); os.chdir(root)
from app import create_app, init_db
from app.config import TestConfig
from app.seed import seed
tmp = tempfile.mkdtemp()
class C(TestConfig):
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{tmp}/m.db"; UPLOAD_DIR = tmp
app = create_app(C)
def measure(page):
    body = page.split("<main", 1)[-1]
    body = re.sub(r"<script.*?</script>|<style.*?</style>", "", body, flags=re.S)
    fields = len(re.findall(r"<(?:input|textarea|select)(?![^>]*type=\"(?:hidden|submit)\")", body))
    radios = len(re.findall(r'type="radio"', body)); checks = len(re.findall(r'type="checkbox"', body))
    options = len(re.findall(r"<option", body))
    required = len(re.findall(r"<(?:input|textarea|select)[^>]*\brequired\b", body))
    folded = len(re.findall(r"<details", body))
    text = html.unescape(re.sub(r"<[^>]+>", " ", body)); words = len(text.split())
    return dict(fields=fields, required=required, choices=radios + checks + options, folded=folded, words=words)
with app.app_context():
    init_db(); seed()
    c = app.test_client()
    c.post("/login/nafath", data={"national_id": "1087654321", "confirmed": "1"})
    from app.models import Provider
    mada = next(p for p in Provider.query.all() if p.name.startswith("مدى"))
    out = {"1": measure(c.get("/b/new").get_data(as_text=True))}
    r = c.post("/b/new", data={"sector": "telecom", "provider_id": mada.id})
    cid = int(r.headers["Location"].split("/c/")[1].split("/")[0])
    out["2"] = measure(c.get(f"/b/c/{cid}/step/report").get_data(as_text=True))
    c.post(f"/b/c/{cid}/step/report", data={"report_no": "MD-7781240", "service_number": "0551284821"})
    out["3"] = measure(c.get(f"/b/c/{cid}/step/details").get_data(as_text=True))
    c.post(f"/b/c/{cid}/step/details", data={"subject": "رسوم", "description": "ظهرت رسوم خدمة لم أطلبها في الفاتورة وراجعت الشركة."})
    out["4"] = measure(c.get(f"/b/c/{cid}/step/attachments").get_data(as_text=True))
    out["5"] = measure(c.get(f"/b/c/{cid}/step/review").get_data(as_text=True))
print(json.dumps(out))
