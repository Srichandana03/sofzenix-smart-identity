"""QR production behaviour: uniqueness, destinations per card type, deletion, archive, suspension, disabled profile.

Complements test_profiles (revoke/replace/disable), test_verification (printed card decodes and stays stable) and
test_signature (contrast, quiet zone, permanent domain refusal)."""
import re

from app.services import qr as qrsvc
from tests.conftest import API, RESUME, approved_profile


def _resolve(client, token):
    return client.get(f"{API}/public/qr/{token}")


def test_tokens_are_unique_random_and_url_safe(client, make_user, admin):
    tokens = set()
    for _ in range(6):
        p = approved_profile(client, make_user(), admin)
        tok = p["qr_codes"][0]["token"]
        assert re.fullmatch(r"[A-Za-z0-9_-]{16,}", tok), tok  # >= 96 bits, unguessable, no personal data
        tokens.add(tok)
    assert len(tokens) == 6


def test_visiting_and_resume_cards_resolve_to_their_own_public_pages(client, make_user, admin):
    u = make_user()
    vis = approved_profile(client, u, admin)
    res = approved_profile(client, u, admin, **RESUME)
    for prof in (vis, res):
        q = prof["qr_codes"][0]
        assert q["url"] == qrsvc.resolver_url(q["token"])
        body = _resolve(client, q["token"]).json()
        assert body == {"result": "ok", "slug": prof["slug"], "path": f"/p/{prof['slug']}?src=qr"}
        page = client.get(f"{API}/public/profiles/{prof['slug']}").json()
        assert page["type"] == prof["type"]
    assert vis["qr_codes"][0]["token"] != res["qr_codes"][0]["token"]


def test_deleted_profile_qr_is_unknown(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin)
    tok = p["qr_codes"][0]["token"]
    assert client.delete(f"{API}/profiles/{p['id']}", headers=u.headers).status_code == 204
    assert _resolve(client, tok).status_code == 404


def test_disabled_and_suspended_profiles_never_resolve(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin)
    tok = p["qr_codes"][0]["token"]
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "disabled"}, headers=u.headers)
    assert _resolve(client, tok).json() == {"result": "disabled", "slug": None, "path": None}
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "public"}, headers=u.headers)
    assert _resolve(client, tok).json()["result"] == "ok"
    r = client.post(f"{API}/admin/profiles/{p['id']}/review", json={"decision": "suspended", "remarks": "Abuse report"},
                    headers=admin.headers)
    assert r.status_code == 200, r.text
    assert _resolve(client, tok).json()["slug"] is None


def test_url_problem_flags_every_non_permanent_host():
    for bad in ("http://id.sofzenix.com/q/x", "https://localhost/q/x", "https://127.0.0.1/q/x",
                "https://192.168.31.151:3000/q/x", "https://[::1]/q/x", "https://id.sofzenix.test/q/x"):
        assert qrsvc.url_problem(bad), bad
    assert qrsvc.url_problem("https://id.sofzenix.com/q/abc") is None
