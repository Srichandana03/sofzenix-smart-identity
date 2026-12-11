import base64
import hashlib
import hmac
import secrets
import struct
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from threading import Lock

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

ALGORITHM = "HS256"
_ph = PasswordHasher()  # Argon2id, RFC 9106 low-memory profile defaults (m=64 MiB, t=3, p=4)


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return _ph.verify(encoded, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


_DUMMY_HASH = hash_password(secrets.token_hex(8))


def dummy_verify() -> None:
    """Spend the same time as a real check so unknown emails are not distinguishable by timing."""
    verify_password("not-the-password", _DUMMY_HASH)


ADMIN_MIN_PASSWORD_LENGTH = 12  # administrators sign in with email + password only (no second factor)


def admin_password_problem(pw: str) -> str | None:
    """Extra rule for administrator (and operator) accounts, on every way of setting a password: CLI, Settings and
    the emailed reset link."""
    if len(pw) < ADMIN_MIN_PASSWORD_LENGTH:
        return f"Administrator passwords must be at least {ADMIN_MIN_PASSWORD_LENGTH} characters"
    return None


def validate_password_strength(pw: str) -> str:
    if len(pw) < 8:
        raise ValueError("Password must be at least 8 characters")
    if len(pw) > 128:
        raise ValueError("Password must be at most 128 characters")
    if not any(c.isalpha() for c in pw) or not any(c.isdigit() for c in pw):
        raise ValueError("Password must contain letters and numbers")
    return pw


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def create_access_token(user_id: str, session_id: str, purpose: str = "access", minutes: int | None = None) -> str:
    s = get_settings()
    now = datetime.now(UTC)
    payload = {"sub": user_id, "sid": session_id, "typ": purpose, "iat": int(now.timestamp()),
               "exp": int((now + timedelta(minutes=minutes or s.access_token_minutes)).timestamp())}
    return jwt.encode(payload, s.secret_key, algorithm=ALGORITHM)


def decode_token(token: str, purpose: str = "access") -> dict | None:
    try:
        data = jwt.decode(token, get_settings().secret_key, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None
    return data if data.get("typ") == purpose else None


# --------------------------------------------------------------- TOTP (RFC 6238) for admin MFA
def totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _hotp(secret: str, counter: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    o = digest[-1] & 0x0F
    code = (struct.unpack(">I", digest[o:o + 4])[0] & 0x7FFFFFFF) % 1_000_000
    return f"{code:06d}"


def totp_now(secret: str, at: float | None = None) -> str:
    return _hotp(secret, int((at or time.time()) // 30))


def totp_match_step(secret: str | None, code: str, window: int = 1) -> int | None:
    """Time step the code belongs to (within +/- window), or None. Callers store it to block replays."""
    if not secret or not code or not code.isdigit():
        return None
    step = int(time.time() // 30)
    for w in range(-window, window + 1):
        if hmac.compare_digest(_hotp(secret, step + w), code):
            return step + w
    return None


def totp_verify(secret: str, code: str, window: int = 1) -> bool:
    return totp_match_step(secret, code, window) is not None


def totp_accept(user, code: str) -> bool:
    """Verify a TOTP code for `user` and consume it: a code (time step) can be used only once."""
    step = totp_match_step(user.mfa_secret, code)
    if step is None or (user.mfa_last_step is not None and step <= user.mfa_last_step):
        return False
    user.mfa_last_step = step
    return True


def totp_uri(secret: str, email: str) -> str:
    from urllib.parse import quote
    return f"otpauth://totp/Sofzenix:{quote(email)}?secret={secret}&issuer=Sofzenix&digits=6&period=30"


class RateLimiter:
    """In-process sliding window. Per worker only — use Redis when running several instances."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    MAX_KEYS = 50_000  # bound memory: idle keys are pruned when the table grows past this

    def hit(self, key: str, limit: int, window_s: float = 60.0) -> bool:
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > self.MAX_KEYS:
                for k in [k for k, q in self._hits.items() if not q or now - q[-1] > 600]:
                    del self._hits[k]
            q = self._hits[key]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = RateLimiter()
