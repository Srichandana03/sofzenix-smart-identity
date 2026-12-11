"""Tenant isolation, corporate workflows (invitations, imports, departures) and role boundaries."""
import io
import re

from openpyxl import Workbook
from sqlalchemy import select

from app.models import CompanyStatus, EmailOutbox, MemberRole
from tests.conftest import API, add_member, approved_profile, create_profile


def test_users_cannot_touch_each_others_profiles(client, make_user):
    a, b = make_user(), make_user()
    p = create_profile(client, a)
    assert client.get(f"{API}/profiles/{p['id']}", headers=b.headers).status_code == 404
    assert client.patch(f"{API}/profiles/{p['id']}", json={"title": "x"}, headers=b.headers).status_code == 404
    assert client.delete(f"{API}/profiles/{p['id']}", headers=b.headers).status_code == 404
    assert client.post(f"{API}/profiles/{p['id']}/qr-codes", json={}, headers=b.headers).status_code == 404
    assert client.get(f"{API}/profiles/{p['id']}/analytics", headers=b.headers).status_code == 404
    assert client.get(f"{API}/profiles", headers=b.headers).json() == []


def test_company_admin_scope(client, make_company, make_user):
    co_id, hr = make_company("Acme")
    other_co, other_hr = make_company("Globex")
    emp = make_user()
    add_member(co_id, emp)
    personal = create_profile(client, emp)  # employee's own profile
    issued = client.post(f"{API}/profiles", json={"type": "visiting", "display_name": "Emp Card", "title": "Eng",
                                                  "phone": "+91 90000 00000", "for_user_id": str(emp.id)},
                         headers=hr.headers)
    assert issued.status_code == 201, issued.text
    issued = issued.json()
    assert issued["company_issued"] and issued["user_id"] == str(emp.id)
    assert client.get(f"{API}/profiles/{issued['id']}", headers=hr.headers).status_code == 200
    assert client.get(f"{API}/profiles/{personal['id']}", headers=hr.headers).status_code == 404  # personal stays private
    assert client.get(f"{API}/profiles/{issued['id']}", headers=other_hr.headers).status_code == 404
    listed = client.get(f"{API}/profiles", params={"scope": "company"}, headers=hr.headers).json()
    assert [x["id"] for x in listed] == [issued["id"]]
    assert client.get(f"{API}/profiles", params={"scope": "company"}, headers=emp.headers).status_code == 403
    # cannot issue a profile to someone outside the company
    outsider = make_user()
    r = client.post(f"{API}/profiles", json={"type": "visiting", "display_name": "Out Sider", "for_user_id": str(outsider.id)},
                    headers=hr.headers)
    assert r.status_code == 403
    _ = other_co


def test_employee_field_allow_list_on_company_profile(client, make_company, make_user):
    co_id, hr = make_company()
    emp = make_user()
    add_member(co_id, emp)
    issued = client.post(f"{API}/profiles", json={"type": "visiting", "display_name": "Emp", "title": "Eng",
                                                  "for_user_id": str(emp.id)}, headers=hr.headers).json()
    assert client.patch(f"{API}/profiles/{issued['id']}", json={"phone": "+91 91111 11111"},
                        headers=emp.headers).status_code == 200
    r = client.patch(f"{API}/profiles/{issued['id']}", json={"title": "CEO"}, headers=emp.headers)
    assert r.status_code == 403 and "title" in r.json()["detail"]
    assert client.patch(f"{API}/profiles/{issued['id']}/visibility", json={"visibility": "private"},
                        headers=emp.headers).status_code == 403
    assert client.delete(f"{API}/profiles/{issued['id']}", headers=emp.headers).status_code == 403
    client.patch(f"{API}/company", json={"employee_editable_fields": ["title"]}, headers=hr.headers)
    assert client.patch(f"{API}/profiles/{issued['id']}", json={"title": "Staff Eng"},
                        headers=emp.headers).status_code == 200


def _invite_token(db, email):
    db.expire_all()
    body = db.scalars(select(EmailOutbox).where(EmailOutbox.to_email == email)
                      .order_by(EmailOutbox.created_at.desc())).first().body
    return re.search(r"/invite/([\w-]+)", body).group(1)


def test_invitation_single_use_and_email_bound(client, db, make_company, make_user):
    co_id, hr = make_company()
    dept = client.post(f"{API}/company/departments", json={"name": "Sales"}, headers=hr.headers).json()
    joiner = make_user(email="joiner@example.com")
    stranger = make_user()
    r = client.post(f"{API}/company/invitations", json={"email": "joiner@example.com", "designation": "AE",
                                                       "department_id": dept["id"], "profile_type": "visiting"},
                    headers=hr.headers)
    assert r.status_code == 201, r.text
    tok = _invite_token(db, "joiner@example.com")
    info = client.get(f"{API}/company/invitations/lookup/{tok}").json()
    assert info["company"] == "Acme" and info["email_hint"] == "j***@example.com"
    assert client.post(f"{API}/company/invitations/accept", json={"token": tok},
                       headers=stranger.headers).status_code == 403
    r = client.post(f"{API}/company/invitations/accept", json={"token": tok}, headers=joiner.headers)
    assert r.status_code == 200, r.text
    assert client.post(f"{API}/company/invitations/accept", json={"token": tok},
                       headers=joiner.headers).status_code == 410
    mine = client.get(f"{API}/profiles", headers=joiner.headers).json()
    assert len(mine) == 1 and mine[0]["company_issued"] and mine[0]["title"] == "AE"
    members = client.get(f"{API}/company/members", headers=hr.headers).json()
    assert {m["email"] for m in members} == {hr.email, "joiner@example.com"}


def test_unapproved_company_cannot_onboard(client, make_company):
    _, hr = make_company(status=CompanyStatus.PENDING)
    r = client.post(f"{API}/company/invitations", json={"email": "a@example.com"}, headers=hr.headers)
    assert r.status_code == 403 and "verified" in r.json()["detail"]


def test_departure_disables_company_profiles_only(client, make_company, make_user, admin):
    co_id, hr = make_company()
    emp = make_user()
    add_member(co_id, emp)
    personal = approved_profile(client, emp, admin)
    issued = client.post(f"{API}/profiles", json={"type": "visiting", "display_name": "Emp", "title": "Eng",
                                                  "phone": "+91 90000 00000", "for_user_id": str(emp.id)},
                         headers=hr.headers).json()
    from tests.conftest import approve_profile
    issued = approve_profile(client, hr, admin, issued["id"])
    member = next(m for m in client.get(f"{API}/company/members", headers=hr.headers).json() if m["user_id"] == str(emp.id))
    r = client.post(f"{API}/company/members/{member['id']}/deactivate", headers=hr.headers)
    assert r.status_code == 200 and r.json()["status"] == "departed"
    assert client.get(f"{API}/public/profiles/{issued['slug']}").status_code == 404
    assert client.get(f"{API}/public/qr/{issued['qr_codes'][0]['token']}").json()["result"] == "disabled"
    assert client.get(f"{API}/public/profiles/{personal['slug']}").status_code == 200  # survives resignation
    # ex-employee no longer manages the company profile
    assert client.get(f"{API}/company", headers=emp.headers).status_code == 404


def test_last_company_admin_cannot_be_demoted(client, make_company):
    _, hr = make_company()
    me = client.get(f"{API}/company/members", headers=hr.headers).json()[0]
    r = client.patch(f"{API}/company/members/{me['id']}", json={"role": "member"}, headers=hr.headers)
    assert r.status_code == 409


def test_bulk_import_preview_and_commit(client, db, make_company, make_user):
    co_id, hr = make_company()
    existing = make_user(email="already@example.com")
    add_member(co_id, existing)
    csv = ("Employee ID,Name,Email,Phone,Department,Designation,Profile Type,Joining Date\n"
           "E1,Asha Rao,asha@example.com,+91 98765 43210,Sales,AE,visiting,2024-04-01\n"
           "E2,Dup Email,asha@example.com,,Sales,AE,visiting,\n"
           "E3,Bad,not-an-email,,,,,\n"
           "E4,Member,already@example.com,,,,resume,\n"
           "E1,Code Clash,code@example.com,,,,,\n"
           "E5,Bad Date,date@example.com,,,,,31/31/2024\n"
           "E6,Ok Resume,ok@example.com,,Engineering,Dev,resume,01-05-2024\n")
    r = client.post(f"{API}/company/imports", files={"file": ("staff.csv", csv.encode(), "text/csv")},
                    headers=hr.headers)
    assert r.status_code == 201, r.text
    job = r.json()
    errs = {row["row"]: row["errors"] for row in job["rows"]}
    assert errs[2] == [] and errs[8] == []
    assert "duplicate email in file" in errs[3]
    assert "invalid email" in errs[4]
    assert "already a member of this company" in errs[5]
    assert "duplicate employee ID in file" in errs[6]
    assert any("joining date" in e for e in errs[7])
    assert job["success_count"] == 2 and job["failure_count"] == 5
    r = client.post(f"{API}/company/imports/{job['id']}/commit", headers=hr.headers)
    assert r.status_code == 200 and r.json()["success_count"] == 2
    assert client.post(f"{API}/company/imports/{job['id']}/commit", headers=hr.headers).status_code == 409
    names = {d["name"] for d in client.get(f"{API}/company/departments", headers=hr.headers).json()}
    assert names == {"Sales", "Engineering"}
    inv = client.get(f"{API}/company/invitations", headers=hr.headers).json()
    assert {i["email"] for i in inv} == {"asha@example.com", "ok@example.com"}


def test_xlsx_import_and_missing_columns(client, make_company):
    _, hr = make_company()
    wb = Workbook()
    ws = wb.active
    ws.append(["Name", "Email", "Department"])
    ws.append(["Zed", "zed@example.com", "Ops"])
    buf = io.BytesIO()
    wb.save(buf)
    r = client.post(f"{API}/company/imports", files={"file": ("s.xlsx", buf.getvalue(), "application/octet-stream")},
                    headers=hr.headers)
    assert r.status_code == 201 and r.json()["rows"][0]["valid"]
    r = client.post(f"{API}/company/imports", files={"file": ("s.csv", b"Name,Phone\nA,1\n", "text/csv")},
                    headers=hr.headers)
    assert r.status_code == 422 and "email" in r.json()["detail"]


def test_company_qr_export_and_analytics(client, make_company, make_user, admin):
    import zipfile
    co_id, hr = make_company()
    emp = make_user()
    add_member(co_id, emp)
    client.post(f"{API}/profiles", json={"type": "visiting", "display_name": "Emp", "title": "Eng",
                                         "for_user_id": str(emp.id)}, headers=hr.headers)
    z = client.get(f"{API}/company/qr-export", headers=hr.headers)
    assert z.status_code == 200 and len(zipfile.ZipFile(io.BytesIO(z.content)).namelist()) == 1
    a = client.get(f"{API}/company/analytics", headers=hr.headers).json()
    assert a["profiles_total"] == 1 and a["employees_active"] == 2 and a["spend_paise"] == 0
    assert client.get(f"{API}/company/analytics", headers=emp.headers).status_code == 403


def test_operator_cannot_use_admin_or_company_apis(client, operator):
    assert client.get(f"{API}/admin/dashboard", headers=operator.headers).status_code == 403
    assert client.get(f"{API}/company/members", headers=operator.headers).status_code == 403
    assert client.get(f"{API}/printing/jobs", headers=operator.headers).json() == []


def test_company_member_role_member_cannot_admin(client, make_company, make_user):
    co_id, _ = make_company()
    emp = make_user()
    add_member(co_id, emp, MemberRole.MEMBER)
    assert client.get(f"{API}/company/members", headers=emp.headers).status_code == 403
    assert client.get(f"{API}/company", headers=emp.headers).json()["my_role"] == "member"


def test_admin_users_server_side_pagination_filters(client, make_user, admin):
    for i in range(7):
        make_user(name=f"Pager Person {i}", email=f"pager{i}@example.com")
    ops = [make_user("operator", mfa=True) for _ in range(2)]
    r = client.get(f"{API}/admin/users", params={"q": "pager", "limit": 3, "offset": 0, "sort": "email"},
                   headers=admin.headers).json()
    assert r["total"] == 7 and len(r["items"]) == 3 and r["items"][0]["email"] == "pager0@example.com"
    r2 = client.get(f"{API}/admin/users", params={"q": "pager", "limit": 3, "offset": 6, "sort": "email"},
                    headers=admin.headers).json()
    assert [u["email"] for u in r2["items"]] == ["pager6@example.com"]
    r = client.get(f"{API}/admin/users", params={"role": "operator"}, headers=admin.headers).json()
    assert {u["id"] for u in r["items"]} >= {str(o.id) for o in ops} and all("operator" in u["roles"] for u in r["items"])
    assert client.get(f"{API}/admin/users", params={"role": "superuser"}, headers=admin.headers).status_code == 422
    assert client.get(f"{API}/admin/users", params={"limit": 500}, headers=admin.headers).status_code == 422
