from functools import lru_cache
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "dev-insecure-secret-change-me-0123456789abcdef"  # noqa: S105 - sentinel refused in production
DEFAULT_ADMIN_PASSWORD = "ChangeMe!Admin123"  # noqa: S105 - sentinel refused in production


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Sofzenix Smart Digital Identity"
    # demo: a temporary public demonstration (e.g. Render/Vercel). Its own startup checks (demo_problems) keep the
    # security essentials but allow console email, no malware scanner and a temporary https host. Never print PVC
    # cards from a demo: its QR codes point at a temporary domain.
    app_env: Literal["development", "test", "demo", "production"] = "development"
    api_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./dev.db"
    # Connection pool (PostgreSQL only; SQLite ignores these). Per worker process: keep
    # workers x (pool_size + max_overflow) below PostgreSQL max_connections (default 100).
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30  # seconds to wait for a free connection
    db_pool_recycle: int = 1800  # seconds; recycle before proxies/firewalls drop idle connections
    log_format: Literal["text", "json"] = "text"  # json: one JSON object per line, for log shippers
    secret_key: str = INSECURE_DEFAULT_SECRET
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    cookie_secure: bool = False
    access_cookie: str = "sfx_access"
    refresh_cookie: str = "sfx_refresh"
    csrf_cookie: str = "sfx_csrf"
    admin_mfa_required: bool = True
    terms_version: str = "2026-12"

    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    # Public HTTPS origin of the web app (e.g. https://cards.sofzenix.com). QR codes encode {public_web_url}/q/{token}.
    public_web_url: str = "http://localhost:3000"

    storage_backend: Literal["local", "s3", "database"] = "local"
    storage_dir: str = "./storage"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    # Optional host that browsers use for presigned download URLs when it differs from the endpoint the backend
    # reaches (e.g. MinIO on an internal network behind a proxy). Empty: presign with s3_endpoint_url.
    s3_public_endpoint_url: str = ""
    s3_region: str = "ap-south-1"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    signed_url_seconds: int = 3600
    max_upload_mb: int = 5
    malware_scanner: Literal["none", "clamav"] = "none"
    clamav_host: str = "clamav"
    clamav_port: int = 3310

    # Revised client scope (staff-managed identities): the commercial features (orders, payments, pricing, invoices,
    # refunds, shipping, printing-operator workflow and the company self-service portal) and public self-registration
    # are switched off. Their code and tables stay in place and can be re-enabled; while off, their routes return 404
    # and payment settings are not required at startup.
    commerce_enabled: bool = False
    public_signup_enabled: bool = False
    # Profile photos and company logos must be PNG files (client requirement); they are stored as PNG, never
    # re-encoded to JPEG, so transparency and black backgrounds survive.
    png_only_images: bool = True

    payment_provider: Literal["mock", "razorpay"] = "mock"
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""
    razorpay_api_base: str = "https://api.razorpay.com/v1"

    email_backend: Literal["console", "smtp"] = "console"
    email_from: str = "Sofzenix <no-reply@sofzenix.local>"
    support_email: str = "support@sofzenix.local"  # receives public contact-form messages
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = True

    seed_admin_email: str = "admin@sofzenix.local"
    seed_admin_password: str = DEFAULT_ADMIN_PASSWORD

    rate_limit_login_per_minute: int = 10
    rate_limit_public_per_minute: int = 120

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("public_web_url", mode="before")
    @classmethod
    def _web_origin(cls, v):
        """Tolerate copy/paste: " https://verify.example.com/ " -> "https://verify.example.com"."""
        return v.strip().rstrip("/") if isinstance(v, str) else v

    @field_validator("database_url", mode="before")
    @classmethod
    def _psycopg_driver(cls, v):
        """Hosting providers (Render, Neon, Supabase, Heroku) hand out postgres:// or postgresql:// URLs; SQLAlchemy
        needs the psycopg 3 driver named explicitly."""
        if isinstance(v, str):
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def mfa_in_use(self) -> bool:
        """Two-factor (TOTP) sign-in belongs to the switched-off commercial scope (staff, printing operators). The final
        client scope has one administrator who signs in with email and password only (SRS F-15): no code step, no
        authenticator setup, and admin APIs do not check for one."""
        return self.commerce_enabled and self.admin_mfa_required

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_deployed(self) -> bool:
        """Reachable from the internet (production or a temporary demo): API docs off, startup checks on."""
        return self.app_env in ("production", "demo")

    def deploy_problems(self) -> list[str]:
        if self.is_production:
            return self.production_problems()
        return self.demo_problems() if self.app_env == "demo" else []

    def demo_problems(self) -> list[str]:
        """Minimum for a temporary public demonstration. Same essentials as production (secrets, HTTPS, PostgreSQL,
        persistent storage, no default admin password, no commercial features); dev email/scanner allowed."""
        keep = ("SECRET_KEY", "COOKIE_SECURE", "PUBLIC_WEB_URL must be an https", "SQLite", "SMTP_HOST", "S3_BUCKET",
                "S3_PUBLIC_ENDPOINT_URL", "CLAMAV_HOST", "CORS_ORIGINS", "SEED_ADMIN_PASSWORD", "ADMIN_MFA_REQUIRED")
        p = [x for x in self.production_problems() if x.startswith(keep)]
        if self.storage_backend == "local":
            p.append("STORAGE_BACKEND=local loses uploads on hosts without a persistent disk; use database or s3")
        if self.commerce_enabled:
            p.append("COMMERCE_ENABLED is not allowed in a demo deployment (payments would be simulated)")
        return p

    def production_problems(self) -> list[str]:
        """Configuration that must never reach production. The app refuses to start if any apply."""
        p = []
        if self.secret_key == INSECURE_DEFAULT_SECRET or len(self.secret_key) < 32:
            p.append("SECRET_KEY must be a random value of at least 32 characters")
        if self.commerce_enabled and self.payment_provider == "mock":
            p.append("PAYMENT_PROVIDER=mock (simulated payments) is not allowed in production")
        if self.commerce_enabled and self.payment_provider == "razorpay" and not (
                self.razorpay_key_id and self.razorpay_key_secret and self.razorpay_webhook_secret):
            p.append("Razorpay key id, key secret and webhook secret are required")
        if not self.cookie_secure:
            p.append("COOKIE_SECURE must be true (HTTPS only)")
        if not self.public_web_url.startswith("https://"):
            p.append("PUBLIC_WEB_URL must be an https:// origin")
        else:
            from urllib.parse import urlsplit

            from app.services.qr import url_problem
            if problem := url_problem(self.public_web_url.rstrip("/") + "/q/x"):
                p.append(f"PUBLIC_WEB_URL is printed in every QR code and must be the permanent domain: {problem}")
            u = urlsplit(self.public_web_url)
            if u.path not in ("", "/") or u.query or u.fragment or u.username or u.password:
                p.append("PUBLIC_WEB_URL must be only the site origin, e.g. https://verify.example.com "
                         "(no path, query or credentials)")
        if self.database_url.startswith("sqlite"):
            p.append("SQLite is not supported in production; use PostgreSQL")
        if self.email_backend == "smtp" and not self.smtp_host:
            p.append("SMTP_HOST is required when EMAIL_BACKEND=smtp")
        if self.storage_backend == "s3" and not self.s3_bucket:
            p.append("S3_BUCKET is required when STORAGE_BACKEND=s3")
        if self.storage_backend == "s3" and self.s3_public_endpoint_url.startswith("http://"):
            p.append("S3_PUBLIC_ENDPOINT_URL must be https:// (browsers download private files from it)")
        if self.malware_scanner == "clamav" and not self.clamav_host:
            p.append("CLAMAV_HOST is required when MALWARE_SCANNER=clamav")
        if any(o.startswith("http://") for o in self.cors_origins):
            p.append("CORS_ORIGINS must list https:// origins only")
        if any("*" in o for o in self.cors_origins):
            p.append("CORS_ORIGINS must not contain wildcards (credentials are allowed)")
        if self.email_backend == "console":
            p.append("EMAIL_BACKEND=console only logs emails; configure SMTP")
        if self.storage_backend == "local":
            p.append("STORAGE_BACKEND=local is single-node only; configure S3-compatible storage")
        if self.malware_scanner == "none":
            p.append("MALWARE_SCANNER must be configured (clamav)")
        if self.seed_admin_password == DEFAULT_ADMIN_PASSWORD:
            p.append("SEED_ADMIN_PASSWORD must be changed")
        if self.commerce_enabled and not self.admin_mfa_required:
            p.append("ADMIN_MFA_REQUIRED must be true")
        return p


@lru_cache
def get_settings() -> Settings:
    return Settings()
