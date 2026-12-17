"""Production configuration for the final scope on Render with an external MySQL 8.4 server (render.yaml,
docs/RENDER_DEPLOYMENT.md): the documented settings pass the startup checks, and the checks still refuse unsafe ones."""
from pathlib import Path

import yaml

from app.core.config import Settings

ROOT = Path(__file__).resolve().parents[2]
REMOTE = ("mysql+pymysql://sofzenix_app:pw@mysql-sofzenix.example.com:3306/sofzenix"
          "?charset=utf8mb4&ssl_ca=/etc/ssl/certs/ca-certificates.crt")
RENDER = {"app_env": "production", "secret_key": "k" * 64, "cookie_secure": True,
          "public_web_url": "https://cards.sofzenix.com", "cors_origins": "https://cards.sofzenix.com",
          "database_url": REMOTE, "storage_backend": "database", "malware_scanner": "none",
          "email_backend": "smtp", "smtp_host": "smtp.example.com", "commerce_enabled": False,
          "public_signup_enabled": False, "seed_admin_password": ""}


def settings(**kw) -> Settings:
    return Settings(_env_file=None, **{**RENDER, **kw})


def test_documented_render_configuration_passes_the_production_checks():
    assert settings().production_problems() == []


def test_a_network_mysql_server_needs_tls():
    plain = REMOTE.split("&ssl_ca")[0]
    assert any("ssl_ca" in p for p in settings(database_url=plain).production_problems())
    assert any("ssl_ca" in p for p in settings(database_url=plain.replace("mysql-sofzenix.example.com",
                                                                            "8.8.8.8")).production_problems())
    for internal in ("db", "mysql", "localhost", "10.0.0.5", "192.168.1.20", "mysql.internal"):
        assert settings(database_url=plain.replace("mysql-sofzenix.example.com", internal)).production_problems() == []
    assert any("root account" in p for p in settings(database_url=REMOTE.replace("sofzenix_app", "root"))
               .production_problems())


def test_without_a_scanner_only_the_administrator_may_upload():
    assert any("MALWARE_SCANNER" in p for p in settings(commerce_enabled=True, payment_provider="razorpay",
                                                        razorpay_key_id="a", razorpay_key_secret="b",
                                                        razorpay_webhook_secret="c").production_problems())
    assert any("MALWARE_SCANNER" in p for p in settings(public_signup_enabled=True).production_problems())
    assert settings(malware_scanner="clamav").production_problems() == []


def test_production_still_refuses_development_settings():
    problems = " ".join(settings(secret_key="short", cookie_secure=False, public_web_url="http://localhost:3000",
                                 email_backend="console", storage_backend="local",
                                 database_url="sqlite:///x.db").production_problems())
    for needle in ("SECRET_KEY", "COOKIE_SECURE", "https://", "EMAIL_BACKEND=console", "STORAGE_BACKEND=local",
                   "SQLite"):
        assert needle in problems, needle
    onrender = settings(public_web_url="https://sofzenix-web.onrender.com").production_problems()
    assert onrender == []  # allowed to start; printing is refused separately unless the domain is permanent


def test_render_blueprint_is_production_mysql_without_a_render_database():
    bp = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))
    assert "databases" not in bp
    text = (ROOT / "render.yaml").read_text(encoding="utf-8").lower()
    assert "postgres" not in text and "neon" not in text
    api, web = bp["services"]
    env = {e["key"]: e for e in api["envVars"]}
    assert env["APP_ENV"]["value"] == "production" and env["STORAGE_BACKEND"]["value"] == "database"
    assert env["COOKIE_SECURE"]["value"] == "true" and env["SECRET_KEY"].get("generateValue")
    assert env["WEB_CONCURRENCY"]["value"] == "1" and env["RUN_MIGRATIONS"]["value"] == "1"
    for secret in ("DATABASE_URL", "PUBLIC_WEB_URL", "CORS_ORIGINS", "SMTP_PASSWORD"):
        assert env[secret].get("sync") is False and "value" not in env[secret], secret
    assert not any(k.startswith("SEED_ADMIN") for k in env)
    assert api["healthCheckPath"] == "/api/v1/health" and api["rootDir"] == "backend"
    assert web["rootDir"] == "frontend" and {e["key"] for e in web["envVars"]} >= {"BACKEND_URL", "SITE_URL"}


def test_ocr_is_not_part_of_the_production_image():
    req = " ".join(line.split("#")[0] for line in (ROOT / "backend" / "requirements.txt").read_text(encoding="utf-8")
                   .lower().splitlines())
    docker = (ROOT / "backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "rapidocr" not in req and "onnxruntime" not in req
    assert "--warm" not in docker and "OCR_THREADS" not in docker
