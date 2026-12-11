"""QR code generation with Segno.

Cards use error-correction level Q (25% recovery) — tolerant of scuffs and glare on PVC.
Printed QR codes always use dark modules on a white quiet zone of 4 modules (ISO/IEC 18004).
"""
import io
from urllib.parse import quote

import segno

from app.core.config import get_settings

QUIET_ZONE_MODULES = 4
QR_DARK = "#111111"
MIN_MODULE_MM = 0.35  # below this, cheap phone cameras struggle at normal reading distance


def new_token() -> str:
    """Cryptographically random, URL-safe, ~128 bits."""
    import secrets
    return secrets.token_urlsafe(16)


def resolver_url(token: str) -> str:
    return f"{get_settings().public_web_url.rstrip('/')}/q/{quote(token)}"


def url_for(qr) -> str:
    """The URL a QR code encodes. Built from the token and the configured PUBLIC_WEB_URL (the token is the stable
    part), so a LAN test address or a domain move never requires re-issuing tokens; printed cards keep the URL
    frozen in their approved layout."""
    return resolver_url(qr.token)


def url_problem(url: str) -> str | None:
    """Why a URL must not go on a production PVC card (None when it is a permanent public HTTPS address)."""
    import ipaddress
    from urllib.parse import urlsplit
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https":
        return f"QR points to {parts.scheme}:// (production cards need the permanent https:// domain)"
    if host in ("localhost", "") or host.endswith((".local", ".localhost", ".test", ".invalid", ".internal", ".lan")):
        return f"QR points to a local/test host ({host or 'none'})"
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host:  # single-label names (e.g. "sofzenix", an intranet host) are not public domains
            return f"QR points to a host name without a domain ({host})"
        return None
    kind = "a private/local IP address" if not ip.is_global else "an IP address"
    return f"QR points to {kind} ({ip}), not the permanent domain"


def profile_page_url(slug: str) -> str:
    return f"{get_settings().public_web_url.rstrip('/')}/p/{quote(slug)}"


def make(data: str) -> segno.QRCode:
    return segno.make(data, error="q", micro=False, boost_error=False)


def matrix_rows(data: str) -> list[str]:
    """QR modules without quiet zone, as rows of '0'/'1'."""
    q = make(data)
    return ["".join("1" if m else "0" for m in row) for row in q.matrix_iter(border=0)]


def svg(data: str, scale: int = 8) -> bytes:
    out = io.BytesIO()
    make(data).save(out, kind="svg", scale=scale, border=QUIET_ZONE_MODULES, dark=QR_DARK, light="#ffffff",
                    xmldecl=False, svgns=True)
    return out.getvalue()


def png(data: str, scale: int = 10) -> bytes:
    out = io.BytesIO()
    make(data).save(out, kind="png", scale=scale, border=QUIET_ZONE_MODULES, dark=QR_DARK, light="#ffffff",
                    dpi=300)
    return out.getvalue()


def module_size_mm(rows: list[str], box_mm: float) -> float:
    return box_mm / (len(rows) + 2 * QUIET_ZONE_MODULES)
