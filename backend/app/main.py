import hmac
import logging
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.api.routes import (
    admin,
    assets,
    auth,
    company,
    designs,
    identities,
    notifications,
    orders,
    printing,
    profiles,
    public,
    sharing,
    submissions,
)
from app.core.concurrency import ConcurrencyLimit
from app.core.config import get_settings
from app.core.deps import Principal, get_principal, require_commerce
from app.core.logging_config import configure_logging
from app.db.session import SessionLocal, get_db
from app.models import CardTemplate, Profile, TemplateVersion
from app.services import templates as tpl
from app.services.client_designs import CLIENT_DESIGNS
from app.services.template_specs import SPECS

configure_logging(get_settings().log_format)
log = logging.getLogger("sofzenix")
CSRF_EXEMPT = ("/payments/webhook",)


def sync_templates(db: Session) -> None:
    """Upsert the built-in templates. A changed spec becomes a new immutable TemplateVersion."""
    for code, meta in {**SPECS, **CLIENT_DESIGNS}.items():
        t = db.scalar(select(CardTemplate).where(CardTemplate.code == code))
        if not t:
            t = CardTemplate(code=code, name=meta["name"], description=meta["description"], type=meta["type"],
                             orientation=meta["orientation"], sort_order=meta["sort"])
            db.add(t)
            db.flush()
        t.premium = bool(meta.get("premium", False))
        t.name, t.description = meta["name"], meta["description"]  # built-in catalogue text follows the code
        if t.current_version and t.current_version.spec == meta["spec"]:
            continue
        last = max((v.version for v in db.scalars(select(TemplateVersion).where(TemplateVersion.template_id == t.id))),
                   default=0)
        v = TemplateVersion(template_id=t.id, version=last + 1, spec=meta["spec"])
        db.add(v)
        db.flush()
        t.current_version_id, t.orientation = v.id, meta["orientation"]
    db.commit()


def create_app() -> FastAPI:
    s = get_settings()
    if s.is_deployed:
        problems = s.deploy_problems()
        if problems:
            raise RuntimeError(f"Refusing to start in {s.app_env}:\n- " + "\n- ".join(problems))

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        tpl.register_fonts()
        try:
            with SessionLocal() as db:
                sync_templates(db)
        except Exception:  # noqa: BLE001 - tables may not exist before the first migration
            log.warning("Template sync skipped (run `alembic upgrade head`)")
        yield

    app = FastAPI(title=s.app_name, version="0.2.0", lifespan=lifespan,
                  docs_url=None if s.is_deployed else f"{s.api_prefix}/docs",
                  openapi_url=None if s.is_deployed else f"{s.api_prefix}/openapi.json")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
                       allow_headers=["Content-Type", "Authorization", "X-CSRF-Token"])

    @app.middleware("http")
    async def csrf_and_headers(request: Request, call_next):
        # Double-submit CSRF check for cookie-authenticated unsafe requests. Bearer-token clients are exempt.
        if request.method not in ("GET", "HEAD", "OPTIONS") and not request.url.path.endswith(CSRF_EXEMPT) \
                and not request.headers.get("authorization") \
                and (request.cookies.get(s.access_cookie) or request.cookies.get(s.refresh_cookie)):
            cookie, header = request.cookies.get(s.csrf_cookie, ""), request.headers.get("x-csrf-token", "")
            if not cookie or not hmac.compare_digest(cookie, header):
                return JSONResponse({"detail": "CSRF token missing or invalid"}, status_code=403)
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if s.cookie_secure:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if request.url.path.startswith("/api/") and not request.url.path.endswith(("/docs", "/openapi.json")):
            # API responses are data, never pages: nothing may execute or frame them (defence in depth for
            # served uploads and PDFs).
            pdf = response.headers.get("content-type", "").startswith("application/pdf")  # sandbox blocks PDF viewers
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"
                                        + ("" if pdf else "; sandbox"))
        if request.url.path.startswith("/api/") and "Cache-Control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
        return response

    # Outermost: no more API requests in progress than database connections (see app/core/concurrency.py).
    app.add_middleware(ConcurrencyLimit, limit=s.request_limit, exempt=(f"{s.api_prefix}/health",))

    @app.exception_handler(ValidationError)
    async def validation(request: Request, exc: ValidationError):  # bodies validated inside handlers
        errors = [{k: v for k, v in e.items() if k in ("loc", "msg", "type")} for e in exc.errors()]
        return JSONResponse({"detail": jsonable_encoder(errors)}, status_code=422)

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):  # never leak stack traces to clients
        log.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"detail": "Internal server error"}, status_code=500)

    api = APIRouter(prefix=s.api_prefix)
    for r in (auth.router, assets.router, profiles.router, sharing.router, public.router, designs.router,
              identities.router, submissions.public_router, submissions.router, admin.router, notifications.router):
        api.include_router(r)
    # Commercial scope (orders, payments, invoices, refunds, shipping, printing operators, company self-service).
    # Off unless COMMERCE_ENABLED=true: every route answers 404, checked per request.
    for r in (orders.router, company.router, printing.router):
        api.include_router(r, dependencies=[Depends(require_commerce)])

    @api.get("/health", tags=["system"])
    def health(db: Session = Depends(get_db)):
        db.execute(text("SELECT 1"))
        out = {"status": "ok", "env": s.app_env,
               "features": {"commerce": s.commerce_enabled, "public_signup": s.public_signup_enabled}}
        if s.commerce_enabled:
            out |= {"payment_provider": s.payment_provider, "payments_simulated": s.payment_provider == "mock"}
        return out

    @api.get("/analytics/me", tags=["analytics"])
    def my_analytics(days: int = Query(30, ge=1, le=365), p: Principal = Depends(get_principal),
                     db: Session = Depends(get_db)):
        ids = db.scalars(select(Profile.id).where(Profile.user_id == p.id)).all()
        return profiles.analytics_for(db, list(ids), days)

    @api.get("/fonts/{name}", tags=["system"], include_in_schema=False)
    def font(name: str):
        if name not in tpl.font_files():
            return JSONResponse({"detail": "Not found"}, status_code=404)
        return FileResponse(tpl.FONT_DIR / name, media_type="font/ttf",
                            headers={"Cache-Control": "public, max-age=31536000, immutable"})

    app.include_router(api)
    return app


app = create_app()
