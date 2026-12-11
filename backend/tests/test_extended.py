"""Session 4 additions: resume files, media deletion, corporate credit, batches, reports, data export/deletion,
review notifications."""
import csv
import io
import json

import pypdfium2
from pypdf import PdfReader

from tests.conftest import (
    API,
    PASSWORD,
    RESUME,
    approved_design,
    approved_profile,
    create_profile,
    new_order,
    paid_order,
    png_bytes,
)


def _real_pdf() -> bytes:
    import io as _io

    from reportlab.pdfgen import canvas as _canvas
    buf = _io.BytesIO()
    c = _canvas.Canvas(buf)
    c.drawString(72, 720, "Resume")
    c.save()
    return buf.getvalue()


PDF = _real_pdf()


def _pdf_text(data: bytes) -> str:
    return " ".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


def test_owner_resume_pdf_preview_respects_audience(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin, **RESUME)
    client.patch(f"{API}/profiles/{p['id']}/privacy", json={"rules": {"phone": "hidden"}}, headers=u.headers)
    owner = client.get(f"{API}/profiles/{p['id']}/resume/pdf", headers=u.headers)
    public = client.get(f"{API}/profiles/{p['id']}/resume/pdf", params={"audience": "public", "source": "published"},
                        headers=u.headers)
    assert owner.status_code == public.status_code == 200
    assert "99887" in _pdf_text(owner.content)
    assert "99887" not in _pdf_text(public.content)
    assert "99887" not in _pdf_text(client.get(f"{API}/public/profiles/{p['slug']}/resume").content)
    stranger = make_user()
    assert client.get(f"{API}/profiles/{p['id']}/resume/pdf", headers=stranger.headers).status_code == 404


def test_resume_upload_endpoint_validates_and_attaches(client, make_user):
    u = make_user()
    p = create_profile(client, u, **RESUME)
    bad = client.post(f"{API}/profiles/{p['id']}/resume/upload",
                      files={"file": ("x.pdf", b"not a pdf", "application/pdf")}, headers=u.headers)
    assert bad.status_code == 422
    ok = client.post(f"{API}/profiles/{p['id']}/resume/upload", files={"file": ("cv.pdf", PDF, "application/pdf")},
                     headers=u.headers)
    assert ok.status_code == 200 and ok.json()["resume_asset_id"]


def test_media_delete_detaches_and_guards_orders(client, make_user, admin):
    u = make_user()
    photo = client.post(f"{API}/media", data={"kind": "photo"}, files={"file": ("p.png", png_bytes(), "image/png")},
                        headers=u.headers).json()
    p = create_profile(client, u, photo_asset_id=photo["id"])
    other = make_user()
    assert client.delete(f"{API}/media/{photo['id']}", headers=other.headers).status_code == 404
    assert client.delete(f"{API}/media/{photo['id']}", headers=u.headers).status_code == 204
    assert client.get(f"{API}/profiles/{p['id']}", headers=u.headers).json()["content"]["photo_asset_id"] is None
    # a photo printed on a card in an unfinished order cannot be deleted
    photo2 = client.post(f"{API}/media", data={"kind": "photo"}, files={"file": ("p.png", png_bytes(), "image/png")},
                         headers=u.headers).json()
    prof = approved_profile(client, u, admin, **RESUME, photo_asset_id=photo2["id"])
    d = approved_design(client, u, admin, prof["id"], code="resume_pro")
    paid_order(client, u, d["id"])
    assert client.delete(f"{API}/media/{photo2['id']}", headers=u.headers).status_code == 409


def test_corporate_credit_only_for_verified_company_orders(client, make_user, make_company, admin, operator):
    from tests.conftest import add_member
    co_id, hr = make_company()
    emp = make_user("employee")
    add_member(co_id, emp)
    issued = client.post(f"{API}/profiles", json={"type": "visiting", "display_name": "Emp Loyee", "title": "Engineer",
                                                  "email": "e@example.com", "for_user_id": str(emp.id)},
                         headers=hr.headers).json()
    client.post(f"{API}/profiles/{issued['id']}/submit", headers=hr.headers)
    client.post(f"{API}/admin/profiles/{issued['id']}/review", json={"decision": "approved"}, headers=admin.headers)
    d = approved_design(client, hr, admin, issued["id"])
    order = new_order(client, hr, d["id"], qty=30)
    assert order["company_id"] == str(co_id)
    detail = client.get(f"{API}/admin/orders/{order['id']}", headers=admin.headers).json()
    assert "authorize_credit" in {a["action"] for a in detail["actions"]}
    assert client.post(f"{API}/admin/orders/{order['id']}/queue", json={}, headers=admin.headers).status_code == 409
    r = client.post(f"{API}/admin/orders/{order['id']}/authorize-credit", json={"reason": "Annual contract #42"},
                    headers=admin.headers)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "design_approved" and r.json()["payment_status"] == "credit_authorized"
    assert client.post(f"{API}/admin/orders/{order['id']}/queue", json={}, headers=admin.headers).status_code == 200
    logs = client.get(f"{API}/admin/audit-logs", params={"action": "order.corporate_credit"}, headers=admin.headers)
    assert logs.json()["total"] >= 1
    # individual orders are never eligible
    u = make_user()
    p = approved_profile(client, u, admin)
    o2 = new_order(client, u, approved_design(client, u, admin, p["id"])["id"])
    r = client.post(f"{API}/admin/orders/{o2['id']}/authorize-credit", json={"reason": "please"},
                    headers=admin.headers)
    assert r.status_code == 409


def test_print_batch_merges_jobs_for_assigned_operator(client, make_user, admin, operator):
    u = make_user()
    p = approved_profile(client, u, admin)
    d = approved_design(client, u, admin, p["id"])
    ids = []
    for _ in range(2):
        o = paid_order(client, u, d["id"])
        client.post(f"{API}/admin/orders/{o['id']}/queue", json={"operator_id": str(operator.id)}, headers=admin.headers)
        ids += [j["id"] for j in client.get(f"{API}/printing/jobs", headers=operator.headers).json()
                if j["order_id"] == o["id"]]
    r = client.get(f"{API}/printing/batch.pdf", params={"job_ids": ",".join(ids), "kind": "card"},
                   headers=operator.headers)
    assert r.status_code == 200
    assert len(pypdfium2.PdfDocument(r.content)) == 4  # 2 jobs x (front + back)
    other = make_user("operator", mfa=True)
    assert client.get(f"{API}/printing/batch.pdf", params={"job_ids": ids[0]}, headers=other.headers).status_code == 404


def test_admin_reports_and_lists(client, make_user, admin):
    u = make_user()
    p = approved_profile(client, u, admin)
    o = paid_order(client, u, approved_design(client, u, admin, p["id"])["id"])
    client.post(f"{API}/admin/orders/{o['id']}/refund", json={"amount_paise": 1000, "reason": "Goodwill"},
                headers=admin.headers)
    r = client.get(f"{API}/admin/reports/orders.csv", headers=admin.headers)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(r.text)))
    row = next(x for x in rows if x["order_number"] == o["order_number"])
    assert row["simulated_payment"] == "True"
    for kind in ("payments", "refunds", "users", "companies", "profiles"):
        assert client.get(f"{API}/admin/reports/{kind}.csv", headers=admin.headers).status_code == 200
    refunds = client.get(f"{API}/admin/refunds", headers=admin.headers).json()
    assert refunds[0]["order_number"] == o["order_number"] and refunds[0]["is_simulated"]
    assert client.get(f"{API}/admin/shipments", headers=admin.headers).status_code == 200
    assert client.get(f"{API}/admin/reports/orders.csv", headers=u.headers).status_code == 403


def test_data_export_and_account_deletion(client, make_user, admin, make_company):
    u = make_user()
    p = approved_profile(client, u, admin)
    exp = client.get(f"{API}/auth/me/export", headers=u.headers)
    data = json.loads(exp.content)
    assert data["account"]["email"] == u.email and data["profiles"][0]["slug"] == p["slug"]
    assert client.post(f"{API}/auth/me/delete", json={"password": "wrong", "confirm": "DELETE"},
                       headers=u.headers).status_code == 403
    r = client.post(f"{API}/auth/me/delete", json={"password": PASSWORD, "confirm": "DELETE"}, headers=u.headers)
    assert r.status_code == 200
    assert client.get(f"{API}/public/profiles/{p['slug']}").status_code == 404
    assert client.post(f"{API}/auth/login", json={"email": u.email, "password": PASSWORD}).status_code == 401
    assert client.get(f"{API}/auth/me", headers=u.headers).status_code == 401
    # company owners and staff cannot self-delete
    _, hr = make_company()
    assert client.post(f"{API}/auth/me/delete", json={"password": PASSWORD, "confirm": "DELETE"},
                       headers=hr.headers).status_code == 409
    assert client.post(f"{API}/auth/me/delete", json={"password": PASSWORD, "confirm": "DELETE"},
                       headers=admin.headers).status_code == 409


def test_admins_are_notified_of_submissions(client, make_user, admin):
    u = make_user()
    p = create_profile(client, u)
    client.post(f"{API}/profiles/{p['id']}/submit", headers=u.headers)
    notes = client.get(f"{API}/notifications", headers=admin.headers).json()["items"]
    assert any(n["title"] == "Profile submitted for review" and p["id"] in (n["link"] or "") for n in notes)
