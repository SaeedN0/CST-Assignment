"""Provider adapters (05-design §3.3). verify_report() receives two numbers only (NFR-16).

MockAdapter reads mock_provider_tickets (A-26). A provider in `portal` mode has no API,
so verification stays `pending` and triage verifies manually (A-39).
"""
import time
from dataclasses import dataclass
from datetime import date

from ..extensions import db
from ..models import IntegrationLog, MockProviderTicket, Provider

# Demo switch: report numbers that simulate an outage of the provider system (B-09d, A-25).
OUTAGE_PREFIX = "DOWN-"


@dataclass
class Verification:
    status: str                  # ok | not_found | unavailable | no_api
    opened_on: date | None = None
    ticket_status: str | None = None


def verify_report(provider: Provider, report_no: str, service_no: str, complaint_id=None) -> Verification:
    t0 = time.monotonic()
    if provider.integration_mode != "api_portal":
        return Verification("no_api")
    if report_no.upper().startswith(OUTAGE_PREFIX):
        res, http = Verification("unavailable"), None
    else:
        row = MockProviderTicket.query.filter_by(provider_id=provider.id, report_no=report_no.strip().upper()).first()
        if row and row.service_number == service_no.strip():
            res, http = Verification("ok", row.opened_on, row.status), 200
        else:
            res, http = Verification("not_found"), 404
    db.session.add(IntegrationLog(provider_id=provider.id, direction="outbound", operation=f"verify {report_no}",
                                  complaint_id=complaint_id,
                                  status={"ok": "ok", "not_found": "not_found", "unavailable": "timeout"}[res.status],
                                  http_status=http, latency_ms=int((time.monotonic() - t0) * 1000) + 120))
    return res
