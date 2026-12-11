"""Real SMTP delivery to the local Mailpit inbox (not an external email provider)."""
import re
import time

from sqlalchemy import select

from app.core.config import get_settings
from app.models import EmailOutbox

from ..conftest import API, PASSWORD


def wait_for(api, to: str, subject: str, timeout=10.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        found = api.get("/api/v1/search", params={"query": f'to:"{to}" subject:"{subject}"'}).json()["messages"]
        if found:
            return api.get(f"/api/v1/message/{found[0]['ID']}").json()
        time.sleep(0.2)
    raise AssertionError(f"no mail '{subject}' to {to}")


def test_registration_email_is_delivered_and_its_link_verifies_the_account(client, smtp, db):
    email = "new.user@example.com"
    r = client.post(f"{API}/auth/register", json={"name": "New User", "email": email, "password": PASSWORD,
                                                 "consent": True})
    assert r.status_code == 201, r.text
    msg = wait_for(smtp, email, "Verify your Sofzenix email")
    assert msg["From"]["Address"] == "no-reply@sofzenix.test"
    assert [t["Address"] for t in msg["To"]] == [email]
    link = re.search(r"(\S+)/verify-email\?token=([A-Za-z0-9_-]+)", msg["Text"])
    assert link and link.group(1) == get_settings().public_web_url
    assert PASSWORD not in msg["Text"]
    client.cookies.clear()  # the link is opened from the mailbox, not the signed-in tab
    assert client.post(f"{API}/auth/verify-email", json={"token": link.group(2)}).json() == {"verified": True}
    row = db.scalar(select(EmailOutbox).where(EmailOutbox.to_email == email))
    assert row.sent is True and row.error is None


def test_password_reset_email_is_delivered_and_works(client, smtp, make_user):
    u = make_user(email="reset.me@example.com")
    assert client.post(f"{API}/auth/forgot-password", json={"email": u.email}).status_code == 202
    msg = wait_for(smtp, u.email, "Reset your Sofzenix password")
    token = re.search(r"/reset-password\?token=([A-Za-z0-9_-]+)", msg["Text"]).group(1)
    r = client.post(f"{API}/auth/reset-password", json={"token": token, "new_password": "N3w!Passw0rd2026"})
    assert r.status_code == 200, r.text
    assert client.post(f"{API}/auth/login", json={"email": u.email, "password": "N3w!Passw0rd2026"}).status_code == 200


def test_unknown_address_gets_no_mail(client, smtp):
    assert client.post(f"{API}/auth/forgot-password", json={"email": "nobody@example.com"}).status_code == 202
    time.sleep(1)
    assert smtp.get("/api/v1/messages").json()["total"] == 0


def test_smtp_outage_keeps_the_outbox_row_and_does_not_fail_the_request(client, smtp, monkeypatch, db):
    monkeypatch.setattr(get_settings(), "smtp_port", 1)  # nothing listens there
    email = "outage@example.com"
    r = client.post(f"{API}/auth/register", json={"name": "Outage", "email": email, "password": PASSWORD,
                                                 "consent": True})
    assert r.status_code == 201, r.text
    row = db.scalar(select(EmailOutbox).where(EmailOutbox.to_email == email))
    assert row.sent is False and row.error
