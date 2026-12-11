"""Real ClamAV (clamd) via the upload endpoints. The EICAR string is the industry-standard, harmless antivirus test
file; it is assembled at runtime so this source file itself is not flagged by desktop antivirus."""
import io

import pytest
from reportlab.pdfgen import canvas
from sqlalchemy import func, select

from app.models import AuditLog, MediaAsset
from app.services import storage

from ..conftest import API, RESUME, create_profile, png_bytes

EICAR = ("X5O!P%@AP[4\\PZX54(P^)7CC)7}$" + "EICAR-STANDARD-ANTIVIRUS-" + "TEST-FILE!$H+H*").encode()


def pdf_bytes() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, "Rahul Mehta - Backend Engineer")
    c.save()
    return buf.getvalue()


def media_count(db) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(MediaAsset))


def test_clamd_answers_and_has_signatures(clamav):
    import socket
    with socket.create_connection((clamav.clamav_host, clamav.clamav_port), timeout=10) as s:
        s.sendall(b"zVERSION\0")
        version = s.recv(4096).decode().strip("\0")
    assert version.startswith("ClamAV "), version
    assert "/" in version  # ClamAV <engine>/<signature db version>/<date>: signatures are loaded


def test_direct_scan_verdicts(clamav):
    assert storage.scan(png_bytes()) == "clean"
    assert storage.scan(pdf_bytes()) == "clean"
    assert storage.scan(EICAR) == "infected"
    assert storage.scan(b"\x89PNG" + bytes(range(256)) * 18000) == "clean"  # ~4.6 MB, below the 5 MB upload limit


@pytest.mark.parametrize("kind", ["photo", "gallery", "cover"])
def test_clean_images_are_accepted_and_marked_clean(client, make_user, clamav, kind):
    owner = make_user()
    r = client.post(f"{API}/media", data={"kind": kind}, files={"file": ("p.png", png_bytes(), "image/png")},
                    headers=owner.headers)
    assert r.status_code == 201, r.text
    assert r.json()["scan_status"] == "clean"


def test_clean_company_logo_and_resume_pdf_are_accepted(client, make_company, make_user, clamav):
    _, hr = make_company()
    r = client.post(f"{API}/media", data={"kind": "logo"}, files={"file": ("logo.png", png_bytes(), "image/png")},
                    headers=hr.headers)
    assert r.status_code == 201 and r.json()["scan_status"] == "clean", r.text
    owner = make_user()
    r = client.post(f"{API}/media", data={"kind": "resume"}, files={"file": ("cv.pdf", pdf_bytes(), "application/pdf")},
                    headers=owner.headers)
    assert r.status_code == 201 and r.json()["scan_status"] == "clean", r.text
    prof = create_profile(client, owner, **RESUME)
    r = client.post(f"{API}/profiles/{prof['id']}/resume/upload",
                    files={"file": ("cv.pdf", pdf_bytes(), "application/pdf")}, headers=owner.headers)
    assert r.status_code == 200, r.text


@pytest.mark.parametrize("kind,name,mime", [("photo", "eicar.png", "image/png"), ("logo", "eicar.png", "image/png"),
                                            ("gallery", "eicar.jpg", "image/jpeg"), ("cover", "x.webp", "image/webp"),
                                            ("resume", "eicar.pdf", "application/pdf")])
def test_eicar_upload_is_rejected_audited_and_not_stored(client, make_company, clamav, db, kind, name, mime):
    _, uploader = make_company()
    before = media_count(db)
    r = client.post(f"{API}/media", data={"kind": kind}, files={"file": (name, EICAR, mime)},
                    headers=uploader.headers)
    assert r.status_code == 422, r.text
    assert r.json()["detail"] == "File rejected by malware scan"
    assert media_count(db) == before
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "media.infected")) == 1


def test_eicar_resume_attachment_is_rejected(client, make_user, clamav, db):
    owner = make_user()
    prof = create_profile(client, owner, **RESUME)
    r = client.post(f"{API}/profiles/{prof['id']}/resume/upload", files={"file": ("cv.pdf", EICAR, "application/pdf")},
                    headers=owner.headers)
    assert r.status_code == 422 and "malware" in r.text
    assert media_count(db) == 0


@pytest.mark.parametrize("host,port", [("clamav", 1), ("no-such-scanner.invalid", 3310)])
def test_scanner_unavailable_fails_closed_for_every_upload_type(client, make_company, clamav, monkeypatch, db,
                                                                host, port):
    monkeypatch.setattr(clamav, "clamav_host", host)
    monkeypatch.setattr(clamav, "clamav_port", port)
    _, uploader = make_company()
    for kind, name, data, mime in (("photo", "p.png", png_bytes(), "image/png"),
                                   ("logo", "l.png", png_bytes(), "image/png"),
                                   ("resume", "cv.pdf", pdf_bytes(), "application/pdf")):
        r = client.post(f"{API}/media", data={"kind": kind}, files={"file": (name, data, mime)},
                        headers=uploader.headers)
        assert r.status_code == 503, (kind, r.text)
        assert "could not be scanned" in r.json()["detail"]
    assert media_count(db) == 0
