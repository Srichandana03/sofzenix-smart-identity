"""Development helpers (refused when APP_ENV=production).

  python -m app.devtools totp            current code for the demo staff TOTP secret
  python -m app.devtools lan             print this computer's LAN address and how to test QR codes with a phone
  python -m app.devtools refresh-cards [--latest-templates]
                                         re-render approved designs that no order uses, so their QR codes follow the
                                         current PUBLIC_WEB_URL (e.g. after switching to a LAN address to test with a
                                         phone, and back). --latest-templates also moves them to the current version
                                         of their template (after a built-in template changed). Paid order snapshots
                                         are never touched.
"""
import sys

from app.core.config import get_settings
from app.core.security import totp_now
from app.seed import DEMO_TOTP_SECRET


def lan_ip() -> str:
    """Primary LAN IPv4 (a UDP 'connect' only selects the outgoing interface; no packet is sent)."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        try:
            sock.connect(("10.255.255.255", 1))
            return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def lan() -> None:
    ip = lan_ip()
    print(f"""LAN QR testing (development only; the phone must be on the same Wi-Fi):
  1. Backend:  PUBLIC_WEB_URL=http://{ip}:3000 CORS_ORIGINS=http://{ip}:3000 python -m uvicorn app.main:app --port 8000
  2. Cards:    PUBLIC_WEB_URL=http://{ip}:3000 python -m app.devtools refresh-cards
  3. Frontend: npx next start --port 3000   (listens on all interfaces)
  4. Scan the QR (designer preview, QR download or printed test card) with the phone camera; it opens
     http://{ip}:3000/q/<token> -> the public profile. If the phone cannot connect, allow Node.js on *private*
     networks in Windows Defender Firewall.
LAN URLs are temporary: the designer warns about them and production refuses to approve or print them. Switch back
to the permanent https domain and run refresh-cards before printing real cards.""")


def refresh_cards(latest_templates: bool = False) -> None:
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.main import sync_templates
    from app.models import CardDesign, CardTemplate, OrderItem, ReviewStatus
    from app.services import cards
    with SessionLocal() as db:
        sync_templates(db)
        used = set(db.scalars(select(OrderItem.design_id)))
        n = 0
        for d in db.scalars(select(CardDesign).where(CardDesign.status == ReviewStatus.APPROVED)):
            if d.id in used:
                continue
            if latest_templates:
                t = db.get(CardTemplate, d.template_version.template_id)
                if t.current_version_id != d.template_version_id:
                    d.template_version_id = t.current_version_id
                    db.flush()
                    db.refresh(d)
            d.approved_layout = cards.design_layout(db, d, use_published=True)
            n += 1
        db.commit()
    print(f"Re-rendered {n} approved design(s) for {get_settings().public_web_url}")


if __name__ == "__main__":
    if get_settings().is_deployed:
        raise SystemExit("Not available in production or demo deployments")
    if sys.argv[1:] == ["totp"]:
        print(totp_now(DEMO_TOTP_SECRET))
    elif sys.argv[1:] == ["lan"]:
        lan()
    elif sys.argv[1:2] == ["refresh-cards"]:
        refresh_cards(latest_templates="--latest-templates" in sys.argv)
    else:
        print(__doc__)
