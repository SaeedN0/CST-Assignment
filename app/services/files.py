"""Attachment storage (NFR-06, A-12): real-type check by magic bytes, 5MB, random stored name."""
import hashlib
import secrets
from pathlib import Path

from flask import current_app

from ..extensions import db
from ..models import Attachment

MAX_BYTES = 5 * 1024 * 1024
MAGIC = {b"%PDF": "application/pdf", b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png"}
CSV_EXT = (".csv",)


class FileRejected(ValueError):
    pass


def sniff(data: bytes, filename: str) -> str:
    for sig, mime in MAGIC.items():
        if data.startswith(sig):
            return mime
    if filename.lower().endswith(CSV_EXT):
        try:
            data[:2048].decode("utf-8")
            return "text/csv"
        except UnicodeDecodeError:
            pass
    raise FileRejected("نوع الملف غير مسموح. المسموح PDF أو JPG أو PNG")


def save(complaint, storage, *, user, source: str, visibility: str) -> Attachment:
    data = storage.read()
    name = Path(storage.filename or "file").name
    if len(data) > MAX_BYTES:
        raise FileRejected(f"الملف {name} حجمه {len(data) / 1048576:.1f}MB وهو أكبر من 5MB. صغّر حجمه أو ارفع صفحة واحدة")
    mime = sniff(data, name)
    stored = secrets.token_hex(16)
    Path(current_app.config["UPLOAD_DIR"], stored).write_bytes(data)
    a = Attachment(complaint_id=complaint.id, uploaded_by=user.id if user else None, source=source,
                   original_name=name, stored_name=stored, mime_type=mime, size_bytes=len(data),
                   sha256=hashlib.sha256(data).hexdigest(), visibility=visibility)
    db.session.add(a)
    db.session.flush()
    return a


def path_of(a: Attachment) -> Path:
    return Path(current_app.config["UPLOAD_DIR"], a.stored_name)
