import io

from pypdf import PdfReader

from tests.conftest import API, RESUME, approve_profile, approved_profile, create_profile, png_bytes


def _pub(client, slug, headers=None, **params):
    return client.get(f"{API}/public/profiles/{slug}", params=params, headers=headers or {})


def test_create_requires_contact_and_designation(client, make_user, admin):
    u = make_user()
    p = create_profile(client, u, email=None, phone=None)
    r = client.post(f"{API}/profiles/{p['id']}/submit", headers=u.headers)
    assert r.status_code == 422 and "contact method" in r.json()["detail"]
    p2 = create_profile(client, u, title=None)
    assert "Designation" in client.post(f"{API}/profiles/{p2['id']}/submit", headers=u.headers).json()["detail"]


def test_unverified_email_cannot_submit(client, make_user):
    u = make_user(verified=False)
    p = create_profile(client, u)
    assert client.post(f"{API}/profiles/{p['id']}/submit", headers=u.headers).status_code == 403


def test_unapproved_content_never_public(client, make_user, admin):
    u = make_user()
    p = create_profile(client, u)
    assert _pub(client, p["slug"]).status_code == 404
    client.post(f"{API}/profiles/{p['id']}/submit", headers=u.headers)
    assert _pub(client, p["slug"]).status_code == 404
    approve_profile_ = client.post(f"{API}/admin/profiles/{p['id']}/review", json={"decision": "approved"},
                                   headers=admin.headers)
    assert approve_profile_.status_code == 200
    r = _pub(client, p["slug"])
    assert r.status_code == 200 and r.json()["content"]["display_name"] == "Priya Sharma"
    # edits go to draft; approved version stays live
    client.patch(f"{API}/profiles/{p['id']}", json={"display_name": "Priya EDITED"}, headers=u.headers)
    assert _pub(client, p["slug"]).json()["content"]["display_name"] == "Priya Sharma"
    d = client.get(f"{API}/profiles/{p['id']}", headers=u.headers).json()
    assert d["status"] == "draft" and d["has_unpublished_changes"]
    # resubmit then changes requested: old version still live
    client.post(f"{API}/profiles/{p['id']}/submit", headers=u.headers)
    r = client.post(f"{API}/admin/profiles/{p['id']}/review", json={"decision": "changes_requested"},
                    headers=admin.headers)
    assert r.status_code == 422  # remarks required
    client.post(f"{API}/admin/profiles/{p['id']}/review", json={"decision": "changes_requested",
                                                                "remarks": "Fix name"}, headers=admin.headers)
    assert _pub(client, p["slug"]).json()["content"]["display_name"] == "Priya Sharma"
    versions = client.get(f"{API}/profiles/{p['id']}/versions", headers=u.headers).json()
    assert [v["version_number"] for v in versions] == [2, 1] and versions[1]["published"]


def test_resume_sections_crud_and_reorder(client, make_user):
    u = make_user()
    p = create_profile(client, u, **RESUME)
    base = f"{API}/profiles/{p['id']}/sections"
    ids = []
    for name in ("Python", "SQL", "Go"):
        r = client.post(f"{base}/skills", json={"name": name, "proficiency": "advanced"}, headers=u.headers)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    assert client.post(f"{base}/skills", json={"name": "X", "proficiency": "guru"}, headers=u.headers).status_code == 422
    assert client.post(f"{base}/services", json={"name": "Consulting"}, headers=u.headers).status_code == 409
    r = client.patch(f"{base}/skills/{ids[1]}", json={"name": "PostgreSQL"}, headers=u.headers)
    assert r.json()["name"] == "PostgreSQL" and r.json()["proficiency"] == "advanced"
    r = client.post(f"{base}/skills/reorder", json={"ids": [ids[2], ids[0], ids[1]]}, headers=u.headers)
    assert [x["name"] for x in r.json()] == ["Go", "Python", "PostgreSQL"]
    assert client.post(f"{base}/skills/reorder", json={"ids": ids[:2]}, headers=u.headers).status_code == 422
    assert client.delete(f"{base}/skills/{ids[0]}", headers=u.headers).status_code == 204
    assert [x["name"] for x in client.get(f"{base}/skills", headers=u.headers).json()] == ["Go", "PostgreSQL"]
    r = client.post(f"{base}/experience", json={"company": "Acme", "role": "Engineer", "is_current": True},
                    headers=u.headers)
    assert r.status_code == 201
    r = client.put(f"{API}/profiles/{p['id']}/resume", json={"experience_years": 5, "availability": "open_to_work"},
                   headers=u.headers)
    assert r.json()["experience_years"] == 5


def test_field_privacy_on_page_vcard_and_resume(client, make_user, admin):
    u = make_user()
    p = create_profile(client, u, **RESUME)
    client.post(f"{API}/profiles/{p['id']}/sections/skills", json={"name": "Kafka"}, headers=u.headers)
    client.post(f"{API}/profiles/{p['id']}/sections/experience", json={"company": "SecretCorp", "role": "Dev"},
                headers=u.headers)
    approve_profile(client, u, admin, p["id"])
    r = client.patch(f"{API}/profiles/{p['id']}/privacy", json={"rules": {"phone": "hidden", "experience": "private"}},
                     headers=u.headers)
    assert r.status_code == 200
    assert client.patch(f"{API}/profiles/{p['id']}/privacy", json={"rules": {"ssn": "hidden"}},
                        headers=u.headers).status_code == 422
    # restrictive change applies immediately to the already-published version
    c = _pub(client, p["slug"]).json()["content"]
    assert c["phone"] is None and c["sections"]["experience"] == [] and c["sections"]["skills"][0]["name"] == "Kafka"
    vcf = client.get(f"{API}/public/profiles/{p['slug']}/vcard").text
    assert "99887" not in vcf and "rahul@example.com" in vcf
    pdf = client.get(f"{API}/public/profiles/{p['slug']}/resume")
    assert pdf.status_code == 200
    text = "".join(pg.extract_text() for pg in PdfReader(io.BytesIO(pdf.content)).pages)
    assert "Kafka" in text and "SecretCorp" not in text and "99887" not in text


def test_private_profile_requires_grant_and_revocation_is_immediate(client, make_user, admin):
    owner, viewer = make_user(), make_user()
    p = approved_profile(client, owner, admin)
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "private"}, headers=owner.headers)
    r = _pub(client, p["slug"], viewer.headers)
    assert r.json()["result"] == "restricted" and "content" not in r.json()
    assert client.get(f"{API}/public/profiles/{p['slug']}/vcard").status_code == 404
    r = client.post(f"{API}/public/profiles/{p['slug']}/access-requests", json={"message": "Met at expo"},
                    headers=viewer.headers)
    assert r.status_code == 201
    req = client.get(f"{API}/access-requests", headers=owner.headers).json()[0]
    assert client.post(f"{API}/access-requests/{req['id']}/decision", json={"decision": "approved"},
                       headers=viewer.headers).status_code == 404  # requester can't approve own request
    client.post(f"{API}/access-requests/{req['id']}/decision", json={"decision": "approved"}, headers=owner.headers)
    assert _pub(client, p["slug"], viewer.headers).json()["result"] == "ok"
    grant = client.get(f"{API}/profiles/{p['id']}/grants", headers=owner.headers).json()[0]
    assert client.delete(f"{API}/grants/{grant['id']}", headers=owner.headers).status_code == 204
    assert _pub(client, p["slug"], viewer.headers).json()["result"] == "restricted"


def test_share_link_expiring(client, make_user, admin):
    owner = make_user()
    p = approved_profile(client, owner, admin)
    client.patch(f"{API}/profiles/{p['id']}/privacy", json={"rules": {"phone": "private"}}, headers=owner.headers)
    assert _pub(client, p["slug"]).json()["content"]["phone"] is None
    link = client.post(f"{API}/profiles/{p['id']}/share-links", json={"expires_in_days": 3},
                       headers=owner.headers).json()
    share = link["url"].split("share=")[1]
    assert _pub(client, p["slug"], share=share).json()["content"]["phone"] == "+91 98765 43210"
    assert _pub(client, p["slug"], share="forged-token-123").json()["content"]["phone"] is None


def test_disabled_and_suspended_profiles_reveal_nothing(client, make_user, admin):
    owner = make_user()
    p = approved_profile(client, owner, admin)
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "disabled"}, headers=owner.headers)
    assert _pub(client, p["slug"]).status_code == 404
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "public"}, headers=owner.headers)
    assert _pub(client, p["slug"]).status_code == 200
    client.post(f"{API}/admin/profiles/{p['id']}/review", json={"decision": "suspended", "remarks": "spam"},
                headers=admin.headers)
    assert _pub(client, p["slug"]).status_code == 404
    assert client.post(f"{API}/profiles/{p['id']}/submit", headers=owner.headers).status_code == 409


def test_qr_resolver_logs_scans_separately_and_respects_status(client, make_user, admin):
    owner = make_user()
    p = approved_profile(client, owner, admin)
    qr = p["qr_codes"][0]
    assert qr["url"] == f"https://id.sofzenix.test/q/{qr['token']}"
    r = client.get(f"{API}/public/qr/{qr['token']}", headers={"User-Agent": "Mozilla/5.0 (iPhone; Mobile)"})
    assert r.json() == {"result": "ok", "slug": p["slug"], "path": f"/p/{p['slug']}?src=qr"}
    _pub(client, p["slug"], src="qr")
    _pub(client, p["slug"])
    a = client.get(f"{API}/profiles/{p['id']}/analytics", headers=owner.headers).json()
    assert a["qr_scans"] == 1 and a["views"] == 2 and a["by_source"] == {"qr": 1, "link": 1}
    # private profile: QR possession grants nothing
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "private"}, headers=owner.headers)
    assert client.get(f"{API}/public/qr/{qr['token']}").json()["result"] == "restricted"
    client.patch(f"{API}/profiles/{p['id']}/visibility", json={"visibility": "public"}, headers=owner.headers)
    # replace: old token revoked, new one works
    new = client.post(f"{API}/qr-codes/{qr['id']}/replace", headers=owner.headers).json()
    assert client.get(f"{API}/public/qr/{qr['token']}").json() == {"result": "revoked", "slug": None, "path": None}
    assert client.get(f"{API}/public/qr/{new['token']}").json()["result"] == "ok"
    client.patch(f"{API}/qr-codes/{new['id']}", json={"status": "disabled"}, headers=owner.headers)
    assert client.get(f"{API}/public/qr/{new['token']}").json()["result"] == "disabled"
    client.patch(f"{API}/qr-codes/{new['id']}", json={"status": "active"}, headers=owner.headers)
    assert client.get(f"{API}/public/qr/{new['token']}").json()["result"] == "ok"
    assert client.get(f"{API}/public/qr/doesnotexist").status_code == 404
    svg = client.get(f"{API}/qr-codes/{new['id']}/download", params={"fmt": "svg"}, headers=owner.headers)
    assert svg.headers["content-type"].startswith("image/svg+xml")


def test_contact_click_events(client, make_user, admin):
    owner = make_user()
    p = approved_profile(client, owner, admin)
    assert client.post(f"{API}/public/profiles/{p['slug']}/events", json={"type": "contact_click",
                                                                         "detail": "phone"}).status_code == 204
    client.get(f"{API}/public/profiles/{p['slug']}/vcard")
    a = client.get(f"{API}/profiles/{p['id']}/analytics", headers=owner.headers).json()
    assert a["contact_clicks"] == 1 and a["vcard_downloads"] == 1


def test_upload_strips_exif_and_rejects_non_images(client, make_user):
    u = make_user()
    # profile photos and logos are PNG-only (revised client scope): a JPEG is refused whatever it is called
    jpeg = client.post(f"{API}/media", data={"kind": "photo"}, files={"file": ("me.png", png_bytes(exif=True), "image/png")},
                       headers=u.headers)
    assert jpeg.status_code == 422 and "PNG" in jpeg.json()["detail"]
    r = client.post(f"{API}/media", data={"kind": "gallery"}, files={"file": ("me.jpg", png_bytes(exif=True), "image/jpeg")},
                    headers=u.headers)
    assert r.status_code == 201, r.text
    a = r.json()
    img = client.get(a["url"])
    assert img.status_code == 200 and b"SecretCam" not in img.content
    bad = client.post(f"{API}/media", data={"kind": "photo"}, files={"file": ("x.png", b"<?php evil", "image/png")},
                      headers=u.headers)
    assert bad.status_code == 422
    assert client.post(f"{API}/media", data={"kind": "resume"}, files={"file": ("r.pdf", b"not a pdf",
                                                                                "application/pdf")},
                       headers=u.headers).status_code == 422
    # signed URL tamper/expiry
    tampered = a["url"].replace("sig=", "sig=0")
    assert client.get(tampered).status_code == 403


def test_photo_reference_must_be_own_asset(client, make_user):
    a, b = make_user(), make_user()
    asset = client.post(f"{API}/media", data={"kind": "photo"}, files={"file": ("me.png", png_bytes(), "image/png")},
                        headers=a.headers).json()
    p = create_profile(client, b)
    r = client.patch(f"{API}/profiles/{p['id']}", json={"photo_asset_id": asset["id"]}, headers=b.headers)
    assert r.status_code == 422


def test_uploaded_resume_pdf_follows_attachments_rule(client, make_user, admin):
    u = make_user()
    p = create_profile(client, u, **RESUME)
    pdf = _real_pdf()
    a = client.post(f"{API}/media", data={"kind": "resume"}, files={"file": ("cv.pdf", pdf, "application/pdf")},
                    headers=u.headers).json()
    r = client.put(f"{API}/profiles/{p['id']}/resume", json={"resume_asset_id": a["id"]}, headers=u.headers)
    assert r.status_code == 200 and r.json()["resume_asset_id"] == a["id"]
    approve_profile(client, u, admin, p["id"])
    got = client.get(f"{API}/public/profiles/{p['slug']}/resume", params={"kind": "uploaded"})
    assert got.status_code == 200 and got.content == pdf
    client.patch(f"{API}/profiles/{p['id']}/privacy", json={"rules": {"attachments": "hidden"}}, headers=u.headers)
    assert client.get(f"{API}/public/profiles/{p['slug']}/resume", params={"kind": "uploaded"}).status_code == 404


def test_public_contact_form_goes_to_support_outbox(client, db):
    from sqlalchemy import select

    from app.models import EmailOutbox
    r = client.post(f"{API}/public/contact", json={"name": "Priya", "email": "priya@example.com", "topic": "corporate",
                                                    "message": "We need 200 cards for our team."})
    assert r.status_code == 202
    assert db.scalar(select(EmailOutbox).where(EmailOutbox.subject.like("[Contact/corporate]%"))) is not None
    assert client.post(f"{API}/public/contact", json={"name": "P", "email": "bad", "message": "short"}).status_code == 422


def _real_pdf() -> bytes:
    import io as _io

    from reportlab.pdfgen import canvas as _canvas
    buf = _io.BytesIO()
    c = _canvas.Canvas(buf)
    c.drawString(72, 720, "Resume")
    c.save()
    return buf.getvalue()
