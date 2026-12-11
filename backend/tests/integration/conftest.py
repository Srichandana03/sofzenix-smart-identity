"""Live local services (deploy/integration/compose.yml): ClamAV, Mailpit (SMTP) and SeaweedFS (S3).

These tests run only with INTEGRATION=1 (set by the stack's `tests` service) and switch each adapter on per test,
so the rest of the suite keeps its defaults. They verify the adapters against real local services; they do not
verify any external production provider."""
import contextlib
import os

import pytest

from app.core.config import get_settings
from app.services import storage

if os.environ.get("INTEGRATION") != "1":  # local services not configured: collect nothing here
    collect_ignore_glob = ["test_*.py"]


@pytest.fixture
def clamav(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "malware_scanner", "clamav")
    monkeypatch.setattr(s, "clamav_host", os.environ["CLAMAV_HOST"])
    monkeypatch.setattr(s, "clamav_port", int(os.environ.get("CLAMAV_PORT", "3310")))
    return s


@pytest.fixture
def smtp(monkeypatch):
    import httpx
    s = get_settings()
    monkeypatch.setattr(s, "email_backend", "smtp")
    monkeypatch.setattr(s, "smtp_host", os.environ["SMTP_HOST"])
    monkeypatch.setattr(s, "smtp_port", int(os.environ.get("SMTP_PORT", "1025")))
    monkeypatch.setattr(s, "smtp_starttls", False)
    monkeypatch.setattr(s, "email_from", "Sofzenix (integration test) <no-reply@sofzenix.test>")
    api = httpx.Client(base_url=os.environ["MAILPIT_API"], timeout=10)
    assert api.delete("/api/v1/messages").status_code == 200  # empty inbox
    yield api
    api.close()


@pytest.fixture
def s3(monkeypatch):
    s = get_settings()
    for k, env in (("s3_endpoint_url", "S3_ENDPOINT_URL"), ("s3_bucket", "S3_BUCKET"), ("s3_region", "S3_REGION"),
                   ("s3_access_key", "S3_ACCESS_KEY"), ("s3_secret_key", "S3_SECRET_KEY")):
        monkeypatch.setattr(s, k, os.environ[env])
    monkeypatch.setattr(s, "s3_public_endpoint_url", "")
    monkeypatch.setattr(s, "storage_backend", "s3")
    storage._s3_clients.clear()
    client = storage._s3_client()
    with contextlib.suppress(client.exceptions.ClientError):  # already exists
        client.create_bucket(Bucket=s.s3_bucket)
    yield client
    storage._s3_clients.clear()
