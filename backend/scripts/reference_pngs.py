"""PNG reference assets of the locked Original ZOZO Black & Gold PVC card and the gold-on-black QR code.

Built with the real application code (identities API, locked template, PDF renderer) from a FICTIONAL sample person
in a throw-away in-memory database, so the files carry no real personal data. The sample QR points at the
placeholder domain cards.example.com: these files are references, never print masters.

Usage (from backend/): python -m scripts.reference_pngs [output_dir]   (default: ../references/png)
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.update(DATABASE_URL="sqlite://", APP_ENV="test", STORAGE_DIR=tempfile.mkdtemp(prefix="sfx-ref-"),
                  PUBLIC_WEB_URL="https://cards.example.com", MALWARE_SCANNER="none", STORAGE_BACKEND="local")

from fastapi.testclient import TestClient  # noqa: E402

from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app, sync_templates  # noqa: E402
from app.models import Base, RoleName, User  # noqa: E402
from app.services import sessions  # noqa: E402

SAMPLE = {"full_name": "Sample Person", "designation": "Designation", "company_name": "Company Name",
          "mobile": "+91 90000 00000", "email": "name@example.com", "website": "https://www.example.com"}


def main(out: Path) -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        sync_templates(db)
        u = User(email="reference@example.com", name="Reference", password_hash="!")  # noqa: S106 - unusable placeholder, no login
        db.add(u)
        db.flush()
        sessions.ensure_role(db, u, RoleName.ADMIN)
        _, token, _ = sessions.start_session(db, u, None, mfa_verified=True)
        db.commit()
    h = {"Authorization": f"Bearer {token}"}
    out.mkdir(parents=True, exist_ok=True)
    with TestClient(app) as c:
        for kind, extra in (("visiting", {}), ("resume", {"professional_summary": "Professional summary."})):
            r = c.post("/api/v1/admin/identities", json={"type": kind, **SAMPLE, **extra}, headers=h)
            r.raise_for_status()
            iid = r.json()["id"]
            c.post(f"/api/v1/admin/identities/{iid}/publish", headers=h).raise_for_status()
            stem = "original-zozo-visiting-card" if kind == "visiting" else "original-zozo-resume-card"
            for k, name in (("png_front", "front-300dpi.png"), ("png_back", "back-300dpi.png"), ("print_pdf", "print.pdf")):
                f = c.get(f"/api/v1/admin/identities/{iid}/card", params={"kind": k}, headers=h)
                f.raise_for_status()
                (out / f"{stem}-{name}").write_bytes(f.content)
            if kind == "visiting":
                qr = c.get(f"/api/v1/admin/identities/{iid}/qr.png", headers=h)
                qr.raise_for_status()
                (out / "qr-gold-on-black-sample.png").write_bytes(qr.content)
    print(f"Wrote reference assets to {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "references" / "png")
