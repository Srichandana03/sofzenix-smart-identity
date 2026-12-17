"""Customer submissions (SRS F-20): public form -> administrator review -> one client record."""
import logging
import os
import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.api.routes import submissions as sub
from app.models import (
    AuditLog,
    CustomerSubmission,
    MediaAsset,
    Profile,
    ProfileVersion,
    QRCode,
    RoleName,
)
from scripts.sample_cards import CARDS, card_pngs
from tests.conftest import API
from tests.test_client_cards import upload_card
from tests.test_physical_cards import check
from tests.test_revised_scope import revised, scan  # noqa: F401 - fixture

FORM = {"full_name": "Ishita Verma", "designation": "Founder", "company_name": "Saffron & Stone",
        "mobile": "+91 98765 00000", "whatsapp": "+91 98765 00000", "email": "ishita@example.com",
        "website": "saffronstone.example", "office_address": "12 MG Road, Bengaluru",
        "social_links": [{"platform": "linkedin", "url": "https://www.linkedin.com/in/example"}],
        "about_company": "Interior styling studio.", "card_design": "royal_gold", "notes": "Matte look please",
        "consent": True}
ADMIN = f"{API}/admin/submissions"


@pytest.fixture(autouse=True)
def _scope(revised):  # noqa: F811
    pass


def token(age: float = 10) -> str:
    payload = f"{int((time.time() - age) * 1000)}.{uuid.uuid4().hex}"
    return f"{payload}.{sub._sign(payload)}"


def send(client, tok=None, **over):
    return client.post(f"{API}/public/submissions", json={**FORM, "form_token": tok or token(), **over})


def submitted(client, admin, **over) -> dict:
    r = send(client, **over)
    assert r.status_code == 201, r.text
    ref = r.json()["reference"]
    item = next(x for x in client.get(ADMIN, headers=admin.headers).json()["items"] if x["reference"] == ref)
    return client.get(f"{ADMIN}/{item['id']}", headers=admin.headers).json()


def count(db, model) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model))


def approve(client, admin, s, publish=False, **over):
    return client.post(f"{ADMIN}/{s['id']}/approve", json={"details": {**s["details"], **over}, "publish": publish},
                       headers=admin.headers)


# ------------------------------------------------------------------ public form
def test_submission_is_stored_privately_and_creates_nothing_public(client, admin, db):
    r = send(client)
    assert r.status_code == 201 and set(r.json()) == {"status", "reference"}  # nothing else is returned
    s = db.scalar(select(CustomerSubmission))
    assert (s.status, s.full_name, s.card_design, s.notes) == ("new", "Ishita Verma", "royal_gold", "Matte look please")
    assert s.details["website"] == "https://saffronstone.example"
    assert s.consent_version == sub.PRIVACY_NOTICE_VERSION and s.consent_at and s.profile_id is None
    assert count(db, Profile) == count(db, QRCode) == 0
    for path in (f"profiles/{s.reference}", f"profiles/{s.id}", f"qr/{s.reference}", f"submissions/{s.id}", "submissions"):
        assert client.get(f"{API}/public/{path}").status_code in (404, 405)
    stats = client.get(f"{API}/admin/identities/stats", headers=admin.headers).json()
    assert stats["submissions_new"] == 1


@pytest.mark.parametrize("over,field", [
    ({"full_name": ""}, "full_name"), ({"full_name": "A"}, "full_name"), ({"mobile": ""}, ""), ({"mobile": "abc"}, "mobile"),
    ({"mobile": "-------"}, ""), ({"email": "nope"}, "email"), ({"email": None}, "email"),
    ({"website": "javascript:alert(1)"}, "website"), ({"consent": False}, "consent"),
    ({"card_design": "neon"}, "card_design"), ({"notes": "x" * 2001}, "notes"),
    ({"social_links": [{"platform": "linkedin", "url": "javascript:alert(1)"}]}, "social_links"),
    ({"social_links": [{"platform": "myspace", "url": "https://x.example"}]}, "social_links")])
def test_invalid_details_are_refused_without_echoing_them(client, db, over, field):
    r = send(client, **over)
    assert r.status_code == 422, r.text
    assert all(set(e) == {"loc", "msg", "type"} for e in r.json()["detail"])
    assert any(field in [str(x) for x in e["loc"]] or not field for e in r.json()["detail"])
    assert "ishita@example.com" not in r.text and count(db, CustomerSubmission) == 0


def test_request_size_type_and_files(client, db):
    assert send(client, about_company="x" * 40_000).status_code == 413
    r = client.post(f"{API}/public/submissions", data={"full_name": "x"})  # a cross-site HTML form
    assert r.status_code == 415
    r = client.post(f"{API}/public/submissions", files={"file": ("a.png", b"x", "image/png")})
    assert r.status_code == 415
    r = client.post(f"{API}/public/submissions", content=b"{bad", headers={"content-type": "application/json"})
    assert r.status_code == 422 and count(db, CustomerSubmission) == 0
    # fields only the administrator may set are ignored
    r = send(client, photo_asset_id=str(uuid.uuid4()), ocr_text="x", status="published", profile_id=str(uuid.uuid4()))
    s = db.scalar(select(CustomerSubmission))
    assert r.status_code == 201 and s.status == "new" and s.details["photo_asset_id"] is None and not s.profile_id


def test_form_token_and_hidden_field(client, db):
    real = client.get(f"{API}/public/submission-form").json()["token"]
    assert send(client, real).status_code == 429  # faster than a person
    assert send(client, token(age=sub.MAX_FORM_SECONDS + 5)).status_code == 409
    for bad in ("x", "1.2.3", real[:-2] + "zz", "", "٣.a.b", "1.a.é"):
        assert send(client, bad).status_code in (409, 429) if bad else True
    r = send(client, reference_code="http://spam.example")
    assert r.status_code == 201 and r.json()["reference"].startswith("SFX-")  # looks normal to the bot
    assert count(db, CustomerSubmission) == 0


def test_duplicates_return_the_same_reference(client, db):
    tok = token()
    first = send(client, tok).json()
    assert send(client, tok).json() == {"status": "already_received", "reference": first["reference"]}  # double click
    assert send(client).json()["reference"] == first["reference"]  # same content from a reloaded form
    assert count(db, CustomerSubmission) == 1
    # the same form again with a correction keeps the latest text, still one submission
    assert send(client, tok, mobile="+91 98765 11111").json()["reference"] == first["reference"]
    db.expire_all()
    assert db.scalar(select(CustomerSubmission)).mobile == "+91 98765 11111"
    assert send(client, full_name="Someone Else").json()["status"] == "received"
    assert count(db, CustomerSubmission) == 2


def test_rate_limits_are_counted_in_the_database(client, db):
    from app.core.security import rate_limiter
    for i in range(sub.PER_SOURCE_PER_HOUR):
        assert send(client, full_name=f"Person {i}").status_code == 201
    rate_limiter.reset()  # as after a restart or in another worker
    r = send(client, full_name="One Too Many")
    assert r.status_code == 429 and count(db, CustomerSubmission) == sub.PER_SOURCE_PER_HOUR
    for s in db.scalars(select(CustomerSubmission)):
        s.created_at = datetime.now(UTC) - timedelta(hours=2)
    db.commit()
    assert send(client, full_name="Later").status_code == 201
    rate_limiter.reset()
    codes = [send(client, email="bad").status_code for _ in range(sub.ATTEMPTS_PER_MINUTE + 1)]
    assert codes[-1] == 429 and set(codes[:-1]) == {422}


def test_hostile_text_is_stored_as_text(client, admin, db):
    s = submitted(client, admin, full_name="Robert'); DROP TABLE users;--", company_name="<script>alert(1)</script>",
                  notes="a\x00b‮c <img src=x onerror=alert(1)>", designation="=HYPERLINK(1)")
    assert s["full_name"] == "Robert'); DROP TABLE users;--" and s["company_name"] == "<script>alert(1)</script>"
    assert s["notes"] == "abc <img src=x onerror=alert(1)>"  # control and direction characters removed
    for q in ("' OR 1=1 --", "%", "_", "\\"):
        assert client.get(ADMIN, params={"q": q}, headers=admin.headers).json()["total"] == 0


def test_unicode_details(client, admin):
    s = submitted(client, admin, full_name="लक्ष्मी नारायण", company_name="తెలుగు స్టూడియో 🌸", designation="निदेशक")
    assert (s["full_name"], s["company_name"]) == ("लक्ष्मी नारायण", "తెలుగు స్టూడియో 🌸")
    assert client.get(ADMIN, params={"q": "తెలుగు"}, headers=admin.headers).json()["total"] == 1


def test_no_personal_details_in_logs_or_audit(client, db, caplog):
    with caplog.at_level(logging.DEBUG):
        send(client)
        send(client, email="broken-address@")
    logged = caplog.text + " ".join(str(a.meta) for a in db.scalars(select(AuditLog)))
    for secret in ("ishita", "Ishita", "98765", "broken-address", "Saffron"):
        assert secret not in logged


# ------------------------------------------------------------------ administrator
def test_only_the_administrator_reads_submissions(client, admin, make_user):
    s = submitted(client, admin)
    calls = [("get", ADMIN), ("get", f"{ADMIN}/new-count"), ("get", f"{ADMIN}/{s['id']}"), ("put", f"{ADMIN}/{s['id']}"),
             ("post", f"{ADMIN}/{s['id']}/status"), ("post", f"{ADMIN}/{s['id']}/approve"), ("delete", f"{ADMIN}/{s['id']}")]
    for method, url in calls:
        assert getattr(client, method)(url).status_code == 401
        for actor in (make_user(), make_user(RoleName.COMPANY_ADMIN), make_user(RoleName.OPERATOR, mfa=True)):
            assert getattr(client, method)(url, headers=actor.headers).status_code == 403
    assert client.get(f"{ADMIN}/{uuid.uuid4()}", headers=admin.headers).status_code == 404


def test_search_and_filter(client, admin):
    a = submitted(client, admin)
    b = submitted(client, admin, full_name="Dev Patel", company_name="Harbour Labs", mobile="+91-90000-12345",
                  email="dev@example.org")

    def found(**params):
        r = client.get(ADMIN, params=params, headers=admin.headers).json()
        return [x["id"] for x in r["items"]]
    assert found() == [b["id"], a["id"]]  # newest first
    assert found(q="ishita") == found(q="saffron") == found(q="ISHITA@EXAMPLE") == found(q=a["reference"]) == [a["id"]]
    assert found(q="9000012345") == found(q="90000 12345") == found(q="harbour") == [b["id"]]
    client.post(f"{ADMIN}/{a['id']}/status", json={"status": "rejected"}, headers=admin.headers).raise_for_status()
    assert found(status="rejected") == [a["id"]] and found(status="new") == [b["id"]]
    counts = client.get(ADMIN, headers=admin.headers).json()["counts"]
    assert counts["new"] == 1 and counts["rejected"] == 1
    assert client.get(ADMIN, params={"status": "nope"}, headers=admin.headers).status_code == 422
    for st in ("approved", "published"):  # follow from the client, never set by hand
        assert client.post(f"{ADMIN}/{b['id']}/status", json={"status": st}, headers=admin.headers).status_code == 422


def test_correct_approve_publish_scan_and_print(client, admin, db):
    """The customer typed a wrong mobile number; the administrator corrects it, adds details, changes the design,
    approves and publishes without typing the rest again."""
    s = submitted(client, admin, mobile="+91 11111 11111")
    assert s["details"]["card_design"] == "royal_gold"
    r = client.put(f"{ADMIN}/{s['id']}", json={**s["details"], "mobile": "+91 98765 00000", "card_design": "aura_white",
                                              "about_person": "Added in review"}, headers=admin.headers)
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["status"] == "under_review" and s["mobile"] == "+91 98765 00000" and s["card_design"] == "aura_white"
    assert s["original"]["mobile"] == "+91 11111 11111" and s["original"]["card_design"] == "royal_gold"
    r = approve(client, admin, s).json()
    c = r["client"]
    assert r["created"] and c["state"] == "draft"
    assert client.get(f"{API}/public/profiles/{c['slug']}").status_code == 404  # approved is not public
    assert (c["mobile"], c["company_name"], c["about_person"], c["card_design"]) == (
        "+91 98765 00000", "Saffron & Stone", "Added in review", "aura_white")
    assert c["social_links"] == s["details"]["social_links"]
    assert c["submission"]["reference"] == s["reference"]
    now = client.get(f"{ADMIN}/{s['id']}", headers=admin.headers).json()
    assert now["status"] == "approved" and now["client"]["id"] == c["id"]
    client.post(f"{API}/admin/identities/{c['id']}/publish", headers=admin.headers).raise_for_status()
    assert client.get(f"{ADMIN}/{s['id']}", headers=admin.headers).json()["status"] == "published"
    assert scan(client, c["qr"]["token"])["slug"] == c["slug"]
    pub = client.get(f"{API}/public/profiles/{c['slug']}").json()
    assert pub["content"]["phone"] == "+91 98765 00000" and "Matte look please" not in str(pub)  # notes stay private
    assert check(client, admin, c["id"])["design"]["code"] == "aura_white"
    client.post(f"{API}/admin/identities/{c['id']}/unpublish", headers=admin.headers).raise_for_status()
    assert client.get(f"{ADMIN}/{s['id']}", headers=admin.headers).json()["status"] == "approved"


def test_repeated_approval_and_publishing_create_one_client(client, admin, db):
    s = submitted(client, admin)
    first = approve(client, admin, s, publish=True).json()
    again = [approve(client, admin, s, publish=True, full_name="Changed Later").json() for _ in range(3)]
    assert first["created"] and not any(x["created"] for x in again)
    assert {x["client_id"] for x in again} == {first["client_id"]}
    assert {x["client"]["qr"]["token"] for x in again} == {first["client"]["qr"]["token"]}
    assert again[-1]["client"]["full_name"] == "Ishita Verma"  # an existing client is not overwritten
    assert count(db, Profile) == count(db, QRCode) == count(db, ProfileVersion) == 1
    # after conversion the submission itself is closed for edits
    for call in (lambda: client.put(f"{ADMIN}/{s['id']}", json=s["details"], headers=admin.headers),
                 lambda: client.post(f"{ADMIN}/{s['id']}/status", json={"status": "rejected"}, headers=admin.headers)):
        assert call().status_code == 409


def test_deleting_a_submission_never_deletes_the_client(client, admin, db):
    s = submitted(client, admin)
    c = approve(client, admin, s, publish=True).json()["client"]
    assert client.delete(f"{ADMIN}/{s['id']}", headers=admin.headers).status_code == 204
    assert client.get(f"{ADMIN}/{s['id']}", headers=admin.headers).status_code == 404
    assert scan(client, c["qr"]["token"])["slug"] == c["slug"]
    d = client.get(f"{API}/admin/identities/{c['id']}", headers=admin.headers).json()
    assert d["state"] == "published" and d["submission"] is None
    t = submitted(client, admin, full_name="Unwanted")
    assert client.delete(f"{ADMIN}/{t['id']}", headers=admin.headers).status_code == 204
    assert count(db, CustomerSubmission) == 0 and count(db, Profile) == 1


def test_deleting_the_client_returns_the_submission_to_review(client, admin, db):
    s = submitted(client, admin)
    c = approve(client, admin, s, publish=True).json()["client"]
    assert client.delete(f"{API}/admin/identities/{c['id']}", headers=admin.headers).status_code == 204
    now = client.get(f"{ADMIN}/{s['id']}", headers=admin.headers).json()
    assert now["status"] == "under_review" and now["client"] is None
    r = approve(client, admin, now).json()
    assert r["created"] and r["client"]["qr"]["token"] != c["qr"]["token"]


def test_files_added_during_review_move_to_the_client(client, admin, db):
    from app.api.routes.identities import _referenced_photo_ids
    from tests.conftest import png_bytes
    s = submitted(client, admin)
    front = upload_card(client, admin, card_pngs(CARDS[1])[0]).json()["id"]
    photo = client.post(f"{API}/admin/identities/photos", files={"file": ("p.png", png_bytes(), "image/png")},
                        headers=admin.headers).json()["id"]
    s = client.put(f"{ADMIN}/{s['id']}", json={**s["details"], "photo_asset_id": photo, "card_front_asset_id": front},
                   headers=admin.headers).json()
    assert s["photo_url"] and s["card_front_url"]
    assert photo in _referenced_photo_ids(db)  # the 24 h clean-up of abandoned uploads leaves it alone
    c = approve(client, admin, s).json()["client"]
    assert (c["photo_asset_id"], c["card_front_asset_id"]) == (photo, front)
    client.delete(f"{ADMIN}/{s['id']}", headers=admin.headers)
    assert count(db, MediaAsset) == 2  # still the client's
    t = submitted(client, admin, full_name="Other")
    f2 = upload_card(client, admin, card_pngs(CARDS[1])[0]).json()["id"]
    client.put(f"{ADMIN}/{t['id']}", json={**t["details"], "card_front_asset_id": f2}, headers=admin.headers)
    client.delete(f"{ADMIN}/{t['id']}", headers=admin.headers)
    assert count(db, MediaAsset) == 2  # an unconverted submission takes its card scan with it


def test_similar_records_are_pointed_out(client, admin):
    a = submitted(client, admin)
    approve(client, admin, a)
    b = submitted(client, admin, full_name="Ishita V", email="ISHITA@example.com")
    assert [x["reference"] for x in b["similar"]["submissions"]] == [a["reference"]]
    assert [x["full_name"] for x in b["similar"]["clients"]] == ["Ishita Verma"]


# ------------------------------------------------------------------ simultaneous requests (real MySQL only)
def _together(n, call):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    gate = Barrier(n)

    def one(i):
        gate.wait()
        return call(i)
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(one, range(n)))


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL", "").startswith("mysql"), reason="needs real row locks")
def test_simultaneous_clicks_create_one_submission_one_client_one_version(client, admin, db):
    tok = token()
    sent = _together(4, lambda i: send(client, tok))
    assert {r.status_code for r in sent} == {201} and len({r.json()["reference"] for r in sent}) == 1
    assert count(db, CustomerSubmission) == 1
    item = client.get(ADMIN, headers=admin.headers).json()["items"][0]
    s = client.get(f"{ADMIN}/{item['id']}", headers=admin.headers).json()
    done = _together(4, lambda i: approve(client, admin, s, publish=True))
    assert {r.status_code for r in done} == {200} and [r.json()["created"] for r in done].count(True) == 1
    assert len({r.json()["client_id"] for r in done}) == 1
    assert count(db, Profile) == count(db, QRCode) == count(db, ProfileVersion) == 1
    url = f"{API}/admin/identities/{done[0].json()['client_id']}"
    pub = _together(3, lambda i: client.post(f"{url}/publish", headers=admin.headers))
    assert {r.status_code for r in pub} == {200}  # version numbers never collide


def test_times_carry_their_time_zone(client, db, admin):
    """MySQL and SQLite keep no zone: a time sent without one is shown 5:30 hours early in India."""
    s = submitted(client, admin)
    db.expire_all()
    assert db.query(CustomerSubmission).one().created_at.utcoffset().total_seconds() == 0
    r = approve(client, admin, s, publish=True)
    assert r.status_code == 200, r.text
    pid = r.json()["client"]["id"]
    d = client.get(f"{API}/admin/identities/{pid}", headers=admin.headers).json()
    for key in ("created_at", "updated_at", "published_at"):
        t = datetime.fromisoformat(d[key])
        assert t.utcoffset() is not None and abs((datetime.now(UTC) - t).total_seconds()) < 120, key
