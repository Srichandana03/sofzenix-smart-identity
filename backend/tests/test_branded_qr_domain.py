"""Sofzenix-branded QR URLs: one setting (PUBLIC_WEB_URL) feeds every QR code and link. Tested with sample branded
HTTPS domains in an isolated configuration (no network: these domains are not contacted and are not claimed live)."""
import io
import zipfile

import pytest
from PIL import Image

from app.api.routes.identities import decode_png
from app.core.config import Settings, get_settings
from app.models import QRCode
from tests.conftest import API
from tests.test_physical_cards import make_client
from tests.test_revised_scope import revised  # noqa: F401 - fixture

BRANDED = "https://verify.sofzenix.com"  # the client's example domain (sample only)
MOVED = "https://cards.sofzenix.in"  # a second sample domain


def downloads(client, admin, ident) -> dict[str, list[str]]:
    """Every generated QR, decoded from the PNG files by an independent reader (zxing-cpp)."""
    get = lambda path, **q: client.get(f"{API}/admin/identities/{ident}/{path}", params=q, headers=admin.headers)  # noqa: E731
    z = zipfile.ZipFile(io.BytesIO(get("visiting-card", side="both").content))
    zipped_back = next(n for n in z.namelist() if n.endswith("-back.png"))
    out = {"qr_png": decode_png(get("qr.png").content),
           "qr_png_standard": decode_png(get("qr.png", style="standard").content),
           "card_back": decode_png(get("visiting-card", side="back").content),
           "card_back_preview": decode_png(get("visiting-card", side="back", inline="true").content),
           "zip_back": decode_png(z.read(zipped_back)),
           "card_front": decode_png(get("visiting-card", side="front").content)}
    assert Image.open(io.BytesIO(z.read(zipped_back))).size == (1012, 638)
    return out


def test_branded_domain_in_every_qr_and_link(client, revised, admin, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "public_web_url", BRANDED)
    d = make_client(client, admin)
    token = d["qr"]["token"]
    url = f"{BRANDED}/q/{token}"
    assert d["qr"]["url"] == url and d["public_url"] == f"{BRANDED}/p/{d['slug']}"
    assert d["qr"]["warning"] is None  # a permanent https domain: no "test host" warning
    got = downloads(client, admin, d["id"])
    assert got == {"qr_png": [url], "qr_png_standard": [url], "card_back": [url], "card_back_preview": [url],
                   "zip_back": [url], "card_front": []}
    chk = client.get(f"{API}/admin/identities/{d['id']}/visiting-card/check", headers=admin.headers).json()
    assert chk["qr"] == {"expected": url, "decoded": [url], "status": "pass", "warning": None}
    assert chk["warnings"] == []
    assert client.get(f"{API}/admin/identities/{d['id']}/qr-check", headers=admin.headers).json()["status"] == "pass"
    # the scanned path resolves to this client (the domain only selects the server; the token identifies the client)
    assert client.get(f"{API}/public/qr/{token}").json()["slug"] == d["slug"]


def test_changing_the_domain_keeps_identifiers_and_regenerates_downloads(client, revised, admin, db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(get_settings(), "public_web_url", BRANDED)
    d = make_client(client, admin)
    before = client.get(f"{API}/admin/identities/{d['id']}", headers=admin.headers).json()
    row = db.query(QRCode).filter_by(token=d["qr"]["token"]).one()
    qr_id, created = row.id, row.created_at

    monkeypatch.setattr(get_settings(), "public_web_url", MOVED)  # the deployment owner changes PUBLIC_WEB_URL
    after = client.get(f"{API}/admin/identities/{d['id']}", headers=admin.headers).json()
    assert (after["id"], after["slug"], after["qr"]["token"]) == (before["id"], before["slug"], before["qr"]["token"])
    db.expire_all()
    row = db.query(QRCode).filter_by(token=d["qr"]["token"]).one()
    assert (row.id, row.created_at) == (qr_id, created)  # nothing rewritten in the database
    url = f"{MOVED}/q/{d['qr']['token']}"
    assert after["qr"]["url"] == url and after["public_url"] == f"{MOVED}/p/{d['slug']}"
    got = downloads(client, admin, d["id"])
    assert {k: v for k, v in got.items() if k != "card_front"} == dict.fromkeys(
        ("qr_png", "qr_png_standard", "card_back", "card_back_preview", "zip_back"), [url])
    assert client.get(f"{API}/public/qr/{d['qr']['token']}").json()["slug"] == d["slug"]


@pytest.mark.parametrize("local", ["http://localhost:3000", "http://192.168.31.151:3000", "http://127.0.0.1:3000"])
def test_local_development_addresses_keep_working(client, revised, admin, monkeypatch, local):  # noqa: F811
    monkeypatch.setattr(get_settings(), "public_web_url", local)
    d = make_client(client, admin)
    url = f"{local}/q/{d['qr']['token']}"
    got = downloads(client, admin, d["id"])
    assert got["qr_png"] == got["card_back"] == got["zip_back"] == [url]
    chk = client.get(f"{API}/admin/identities/{d['id']}/visiting-card/check", headers=admin.headers).json()
    assert chk["qr"]["status"] == "pass" and chk["qr"]["warning"]  # flagged: do not print final cards with it
    assert Settings(app_env="development", public_web_url=local).deploy_problems() == []


PROD = {"app_env": "production", "secret_key": "k" * 40, "cookie_secure": True,
        "database_url": "postgresql+psycopg://u:p@db/x", "email_backend": "smtp", "smtp_host": "smtp.example.com",
        "storage_backend": "s3", "s3_bucket": "b", "malware_scanner": "clamav", "clamav_host": "clamav",
        "seed_admin_password": "a-strong-unique-password"}


def prod_problems(url: str) -> list[str]:
    return [p for p in Settings(**PROD, public_web_url=url, cors_origins=["https://verify.sofzenix.com"])
            .production_problems() if "PUBLIC_WEB_URL" in p]


@pytest.mark.parametrize("url", [BRANDED, f"{BRANDED}/", f"  {BRANDED}/ ", "https://sofzenix.com"])
def test_production_accepts_a_branded_https_origin(url):
    assert prod_problems(url) == []
    assert Settings(**PROD, public_web_url=url).public_web_url in (BRANDED, "https://sofzenix.com")  # normalised


@pytest.mark.parametrize("url,why", [
    ("http://verify.sofzenix.com", "https"),
    ("https://localhost", "local/test host"),
    ("https://localhost:3000", "local/test host"),
    ("https://127.0.0.1", "private/local IP"),
    ("https://192.168.31.151:3000", "private/local IP"),
    ("https://10.0.0.5", "private/local IP"),
    ("https://172.16.4.2", "private/local IP"),
    ("https://[::1]", "private/local IP"),
    ("https://8.8.8.8", "an IP address"),
    ("https://sofzenix", "without a domain"),
    ("https://verify.sofzenix.local", "local/test host"),
    ("https://verify.sofzenix.com/app", "only the site origin"),
    ("https://verify.sofzenix.com/?x=1", "only the site origin"),
    ("https://user:pw@verify.sofzenix.com", "only the site origin"),
])
def test_production_rejects_local_private_and_non_https_addresses(url, why):
    problems = prod_problems(url)
    assert problems and any(why in p for p in problems), problems


def test_documented_hostinger_configuration_passes_the_production_checks():
    """docs/PRODUCTION_DEPLOYMENT.md: one VPS, card images in PostgreSQL, SMTP mailbox, ClamAV from the compose file."""
    s = Settings(_env_file=None, app_env="production", secret_key="k" * 64, cookie_secure=True,
                 public_web_url="https://verify.sofzenix.com", cors_origins="https://verify.sofzenix.com",
                 database_url="postgresql+psycopg://u:p@db:5432/sofzenix", storage_backend="database",
                 email_backend="smtp", smtp_host="smtp.example.com", malware_scanner="clamav", clamav_host="clamav",
                 seed_admin_password="a-strong-unique-password", commerce_enabled=False, admin_mfa_required=True)
    assert s.production_problems() == []
