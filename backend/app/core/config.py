from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "dev-insecure-secret-change-me-0123456789abcdef"  # noqa: S105 - sentinel refused in production
# A password published in earlier development examples: refused in production if an old .env file still contains it.
DEFAULT_ADMIN_PASSWORD = "ChangeMe!Admin123"  # noqa: S105


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Sofzenix Smart Digital Identity"
    # demo: a temporary public demonstration (e.g. Render/Vercel). Its own startup checks (demo_problems) keep the
    # security essentials but allow console email, no malware scanner and a temporary https host. Never print PVC
    # cards from a demo: its QR codes point at a temporary domain.
    app_env: Literal["development", "test", "demo", "production"] = "development"
    api_prefix: str = "/api/v1"

    database_url: str = "sqlite:///./dev.db"
    # Connection pool (MySQL/PostgreSQL; SQLite ignores these). Per worker process: keep
    # workers x (pool_size + max_overflow) well below the server's max_connections (MySQL default 151).
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout: int = 30  # seconds to wait for a free connection
    db_pool_recycle: int = 1800  # seconds; recycle before proxies/firewalls drop idle connections
    # API requests in progress at once per worker (app/core/concurrency.py); 0 = DB_POOL_SIZE + DB_MAX_OVERFLOW,
    # so a request in progress can always get a database connection. Others wait in a queue.
    max_concurrent_requests: int = Field(0, ge=0)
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
    # Optional company brochure (PDF, PNG, JPG/JPEG) per client, stored byte-for-byte in the configured storage. Each
    # brochure is kept in full (Neon Free has ~0.5 GB), so the limit stays small; raise it only if storage allows.
    brochure_max_mb: int = Field(2, ge=1, le=20)
    # clamav: every upload is scanned by clamd before it is stored. none: no scanner. Production accepts none only in the
    # final client scope (commerce and public sign-up off), where the signed-in administrator is the only person who
    # can upload and every file is validated by content (images decoded and re-encoded, brochures structurally checked);
    # clamd needs over 1 GB of memory, more than a 512 MB host has. With commerce or sign-up on, clamav stays required.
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
    # Visiting card upload + OCR (SRS F-02/F-03) was retired at the client's request (2026-12-17): clients are added
    # with the manual form. While false, POST /admin/identities/card-images and /extract return 404. Card images
    # uploaded earlier stay stored and are still shown to the administrator.
    card_upload_enabled: bool = False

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

    # Empty by default: no administrator with a known password is ever created. Use `python -m app.admin_cli
    # create-admin`, or set both to create the first administrator during seeding.
    seed_admin_email: str = ""
    seed_admin_password: str = ""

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
    def _database_driver(cls, v):
        """MySQL URLs use the PyMySQL driver and always talk utf8mb4 (mysql://u:p@db/sofzenix ->
        mysql+pymysql://u:p@db/sofzenix?charset=utf8mb4). postgres:// / postgresql:// URLs (kept working for the
        retained PostgreSQL code path) need the psycopg 3 driver named explicitly."""
        if not isinstance(v, str):
            return v
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        if v.startswith(("mysql://", "mysql+pymysql://")):
            from sqlalchemy.engine import make_url
            url = make_url(v).set(drivername="mysql+pymysql")
            if url.query.get("charset") != "utf8mb4":
                url = url.update_query_dict({"charset": "utf8mb4"})
            return url.render_as_string(hide_password=False)
        return v

    @property
    def request_limit(self) -> int:
        return self.max_concurrent_requests or self.db_pool_size + self.db_max_overflow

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
        """Minimum for a temporary public demonstration. Same essentials as production (secrets, HTTPS, a real database,
        persistent storage, no default admin password, no commercial features); dev email/scanner allowed."""
        keep = ("SECRET_KEY", "COOKIE_SECURE", "PUBLIC_WEB_URL must be an https", "SQLite", "SMTP_HOST", "S3_BUCKET",
                "DATABASE_URL must use the restricted", "S3_PUBLIC_ENDPOINT_URL", "CLAMAV_HOST", "CORS_ORIGINS",
                "SEED_ADMIN_PASSWORD", "ADMIN_MFA_REQUIRED")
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
            p.append("SQLite is not supported in production; use MySQL 8.4")
        elif self.database_url.startswith("mysql"):
            from sqlalchemy.engine import make_url
            url = make_url(self.database_url)
            if (url.username or "").lower() == "root":
                p.append("DATABASE_URL must use the restricted application database user, not the MySQL root account")
            if _remote_host(url.host) and not url.query.get("ssl_ca"):
                p.append("DATABASE_URL points to a MySQL server over the network: add ?ssl_ca=/etc/ssl/certs/"
                         "ca-certificates.crt (or the provider's CA file) so the connection is encrypted and verified")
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
        if self.malware_scanner == "none" and (self.commerce_enabled or self.public_signup_enabled):
            p.append("MALWARE_SCANNER must be configured (clamav) when commerce or public sign-up is enabled")
        if self.seed_admin_password == DEFAULT_ADMIN_PASSWORD:
            p.append("SEED_ADMIN_PASSWORD must be changed")
        if self.commerce_enabled and not self.admin_mfa_required:
            p.append("ADMIN_MFA_REQUIRED must be true")
        return p


def _remote_host(host: str | None) -> bool:
    """A database host reached over a network we do not control: a public name or address. Names without a dot (a
    Docker/Compose service such as "db"), localhost and private addresses are on the same private network."""
    import ipaddress
    host = (host or "").lower()
    if not host or host == "localhost" or "." not in host:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return not host.endswith((".local", ".internal", ".lan"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
