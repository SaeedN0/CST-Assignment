"""Security controls the other tests switch off or could not see (defects BUG-12, BUG-13 of the external review)."""
import re


def _csrf_app(app):
    from app import create_app
    from app.config import TestConfig

    class Cfg(TestConfig):
        SQLALCHEMY_DATABASE_URI = app.config["SQLALCHEMY_DATABASE_URI"]
        UPLOAD_DIR = app.config["UPLOAD_DIR"]
        WTF_CSRF_ENABLED = True
    return create_app(Cfg)


def test_post_without_csrf_token_is_refused(app):
    """TestConfig disables CSRF for convenience; the real configuration must refuse a forged POST (NFR)."""
    from app.models import Complaint
    real = _csrf_app(app)
    c = Complaint.query.filter_by(state="in_study").first()
    cl = real.test_client()
    with real.app_context():
        r = cl.get("/login/password")
        token = re.search(r'name="csrf_token" value="([^"]+)"', r.get_data(as_text=True)).group(1)
        assert cl.post("/login/password", data={"email": c.researcher.email, "password": "Demo@1234"}).status_code == 400
        assert cl.post("/login/password", data={"email": c.researcher.email, "password": "Demo@1234",
                                                "csrf_token": token}).status_code == 302
        assert cl.post(f"/staff/c/{c.id}/act/add_note", data={"note": "forged"}).status_code == 400


def test_api_json_never_carries_identity_even_escaped(app, client):
    """The API answers JSON with escaped Arabic; check the decoded payload, not the raw bytes (BUG-12)."""
    import json
    from app.models import Complaint, Provider
    mada = next(p for p in Provider.query.all() if p.name.startswith("مدى"))
    c = Complaint.query.filter_by(provider_id=mada.id, state="referred").first()
    r = client.get(f"/api/v1/complaints/{c.ref_no}", headers={"Authorization": "Bearer cms_demo_mada_0123456789abcdef"})
    body = json.dumps(r.get_json(), ensure_ascii=False)
    assert r.status_code == 200 and c.ref_no in body
    assert c.beneficiary.full_name not in body
    if c.beneficiary.profile:
        assert c.beneficiary.profile.id_number not in body
    if c.address_district:
        assert c.address_district not in body


def test_passwords_and_api_keys_are_hashed(app):
    from app.models import ProviderApiKey, User
    u = User.query.filter(User.password_hash.isnot(None)).first()
    assert u.password_hash.startswith(("scrypt:", "pbkdf2:")) and "Demo@1234" not in u.password_hash
    k = ProviderApiKey.query.first()
    assert len(k.key_hash) == 64 and "cms_demo" not in k.key_hash
