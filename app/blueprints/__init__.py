"""Blueprints: one per portal (05-design §2.3)."""


def register_blueprints(app):
    from . import api, auth, beneficiary, provider, staff
    for m in (auth, beneficiary, staff, provider, api):
        app.register_blueprint(m.bp)
