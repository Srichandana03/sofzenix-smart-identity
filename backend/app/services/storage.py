"""Object storage adapters, signed URLs, upload validation and malware scanning.

- `local`: files under STORAGE_DIR, served by /api/v1/media/{id}?exp=&sig= (HMAC-signed, short-lived).
- `s3`   : any S3-compatible store (AWS S3, MinIO, R2). Requires boto3. Downloads use presigned URLs.
- `database`: bytes in the `stored_files` table, served like `local`. For hosts without a persistent disk or object
  storage (temporary demonstrations, small installations); uploads are capped at MAX_UPLOAD_MB.
"""
import contextlib
import hashlib
import hmac
import io
import logging
import socket
import struct
import time
import uuid
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings

log = logging.getLogger("sofzenix.storage")
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000


class InvalidUpload(ValueError):
    pass


# ------------------------------------------------------------------ backends
def _root() -> Path:
    root = Path(get_settings().storage_dir).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _path(key: str) -> Path:
    root = _root()
    p = (root / key).resolve()
    if root not in p.parents:
        raise ValueError("Invalid storage key")
    return p


_s3_clients: dict[str, object] = {}


def _s3_client(public: bool = False):
    """boto3 client for the configured bucket. public=True signs URLs for S3_PUBLIC_ENDPOINT_URL (if set)."""
    s = get_settings()
    endpoint = (s.s3_public_endpoint_url if public else "") or s.s3_endpoint_url
    if endpoint not in _s3_clients:
        import boto3  # optional dependency, only for STORAGE_BACKEND=s3
        from botocore.config import Config
        _s3_clients[endpoint] = boto3.client(
            "s3", endpoint_url=endpoint or None, region_name=s.s3_region,
            aws_access_key_id=s.s3_access_key or None, aws_secret_access_key=s.s3_secret_key or None,
            config=Config(signature_version="s3v4", s3={"addressing_style": "path" if endpoint else "auto"}))
    return _s3_clients[endpoint]


def _db_file():
    from app.db.session import SessionLocal
    from app.models import StoredFile
    return SessionLocal, StoredFile


def save_bytes(key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
    if get_settings().storage_backend == "database":
        session, model = _db_file()
        with session() as db:
            db.merge(model(key=key, content=data, content_type=content_type, size=len(data)))
            db.commit()
        return key
    if get_settings().storage_backend == "s3":
        _s3_client().put_object(Bucket=get_settings().s3_bucket, Key=key, Body=data, ContentType=content_type)
        return key
    p = _path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)
    return key


def read_bytes(key: str) -> bytes:
    if get_settings().storage_backend == "database":
        session, model = _db_file()
        with session() as db:
            row = db.get(model, key)
            if not row:
                raise FileNotFoundError(key)
            return row.content
    if get_settings().storage_backend == "s3":
        return _s3_client().get_object(Bucket=get_settings().s3_bucket, Key=key)["Body"].read()
    return _path(key).read_bytes()


def exists(key: str) -> bool:
    if get_settings().storage_backend == "database":
        session, model = _db_file()
        with session() as db:
            return db.get(model, key) is not None
    if get_settings().storage_backend == "s3":
        try:
            _s3_client().head_object(Bucket=get_settings().s3_bucket, Key=key)
            return True
        except Exception:  # noqa: BLE001
            return False
    try:
        return _path(key).is_file()
    except ValueError:
        return False


def delete(key: str) -> None:
    if get_settings().storage_backend == "database":
        session, model = _db_file()
        with session() as db:
            row = db.get(model, key)
            if row:
                db.delete(row)
                db.commit()
        return
    if get_settings().storage_backend == "s3":
        _s3_client().delete_object(Bucket=get_settings().s3_bucket, Key=key)
    else:
        with contextlib.suppress(ValueError):
            _path(key).unlink(missing_ok=True)


def new_key(prefix: str, ext: str) -> str:
    return f"{prefix}/{uuid.uuid4().hex}.{ext}"


# ------------------------------------------------------------------ signed URLs
def _sig(asset_id: str, exp: int) -> str:
    return hmac.new(get_settings().secret_key.encode(), f"media:{asset_id}:{exp}".encode(), hashlib.sha256).hexdigest()[:32]


def signed_url(asset_id, key: str | None = None, mime: str | None = None, seconds: int | None = None) -> str:
    s = get_settings()
    exp = int(time.time()) + (seconds or s.signed_url_seconds)
    if s.storage_backend == "s3" and key:
        params = {"Bucket": s.s3_bucket, "Key": key}
        if mime:
            params["ResponseContentType"] = mime
        return _s3_client(public=True).generate_presigned_url("get_object", Params=params,
                                                             ExpiresIn=seconds or s.signed_url_seconds)
    return f"{s.api_prefix}/media/{asset_id}?exp={exp}&sig={_sig(str(asset_id), exp)}"


def verify_signature(asset_id: str, exp: int, sig: str) -> bool:
    return exp >= int(time.time()) and hmac.compare_digest(_sig(asset_id, exp), sig or "")


# ------------------------------------------------------------------ validation
def process_image(data: bytes, png_only: bool = False) -> tuple[bytes, str, int, int]:
    """Decode to validate, then re-encode (drops EXIF/GPS and any appended payload).

    png_only: the decoded file must really be a PNG (the extension and declared type are ignored), and it is stored
    losslessly as PNG with its transparency, never flattened onto a white background or re-encoded to JPEG."""
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        with Image.open(io.BytesIO(data)) as im:
            if png_only and im.format != "PNG":
                raise InvalidUpload("Only PNG images are accepted (JPG/JPEG and other formats are not supported)")
            if im.format not in ALLOWED_IMAGE_FORMATS:
                raise InvalidUpload("Only JPEG, PNG or WEBP images are allowed")
            # Pillow only *errors* above 2x MAX_IMAGE_PIXELS; refuse anything over the limit before decoding.
            if im.width * im.height > MAX_PIXELS:
                raise InvalidUpload(f"Image is too large (max {MAX_PIXELS // 1_000_000} megapixels)")
            im.load()
            im = ImageOps.exif_transpose(im)
            alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
            out = io.BytesIO()
            if png_only:
                im = im.convert("RGBA" if alpha else "RGB")
                im.save(out, "PNG", optimize=True, dpi=(300, 300))
                mime = "image/png"
            elif alpha:
                im = im.convert("RGBA")
                im.save(out, "PNG", optimize=True)
                mime = "image/png"
            else:
                im = im.convert("RGB")
                im.save(out, "JPEG", quality=92, optimize=True, dpi=(300, 300))
                mime = "image/jpeg"
            return out.getvalue(), mime, im.width, im.height
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise InvalidUpload("File is not a valid image") from e


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def validate_png_original(data: bytes) -> tuple[int, int]:
    """Check an upload that must be kept byte-for-byte (a client's visiting card scan): it must really be a PNG
    (signature and decoder agree; the file name and declared type are ignored), decode completely within the pixel
    limit, and end at its IEND chunk (no appended payload). Returns (width, height); the bytes are not changed."""
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    if not data.startswith(PNG_SIGNATURE):
        raise InvalidUpload("Only PNG images are accepted (JPG/JPEG and other formats are not supported)")
    end = data.rfind(b"IEND")
    if end < 0 or end + 8 != len(data):  # "IEND" + 4-byte CRC must be the last bytes
        raise InvalidUpload("The PNG file is damaged or has extra data after the image")
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format != "PNG":
                raise InvalidUpload("Only PNG images are accepted (JPG/JPEG and other formats are not supported)")
            if im.width * im.height > MAX_PIXELS:
                raise InvalidUpload(f"Image is too large (max {MAX_PIXELS // 1_000_000} megapixels)")
            im.load()
            return im.width, im.height
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError) as e:
        raise InvalidUpload("File is not a valid PNG image") from e


# Active content a resume PDF never needs. Checked structurally (dictionary keys and action types across the parsed
# object graph, including object streams), so text that merely contains "/js" never trips it, and hex-escaped
# names (/J#61vaScript) are already decoded by the parser.
PDF_FORBIDDEN_KEYS = {"/JavaScript", "/JS", "/Launch", "/EmbeddedFile", "/EmbeddedFiles", "/RichMedia", "/XFA",
                      "/AA", "/OpenAction"}
PDF_FORBIDDEN_ACTIONS = {"/JavaScript", "/Launch", "/SubmitForm", "/ImportData", "/RichMediaExecute", "/GoToE"}
PDF_MAX_OBJECTS = 200_000


def validate_pdf(data: bytes) -> None:
    from pypdf import PdfReader
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NameObject

    if not data.startswith(b"%PDF-"):
        raise InvalidUpload("File is not a PDF")
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise InvalidUpload("Password-protected or encrypted PDFs are not accepted")
        stack, seen, count = [reader.trailer], set(), 0
        while stack:
            obj = stack.pop()
            if isinstance(obj, IndirectObject):
                ref = (obj.idnum, obj.generation)
                if ref in seen:
                    continue
                seen.add(ref)
                obj = obj.get_object()
            count += 1
            if count > PDF_MAX_OBJECTS:
                raise InvalidUpload("PDF is too complex")
            if isinstance(obj, DictionaryObject):
                for k, v in obj.items():
                    if k in PDF_FORBIDDEN_KEYS or (k == "/S" and isinstance(v, NameObject)
                                                   and v in PDF_FORBIDDEN_ACTIONS):
                        raise InvalidUpload("PDFs with scripts, attachments, forms or automatic actions are not "
                                            "accepted")
                    stack.append(v)
            elif isinstance(obj, ArrayObject):
                stack.extend(obj)
        if len(reader.pages) < 1:
            raise InvalidUpload("PDF has no pages")
    except InvalidUpload:
        raise
    except Exception as e:  # noqa: BLE001 - any parser failure means we cannot vouch for the file
        raise InvalidUpload("File is not a valid PDF") from e


class ScannerUnavailable(RuntimeError):
    """The malware scanner could not give a verdict. Uploads fail closed (HTTP 503); nothing is stored."""


def _clamd_reply(sock: socket.socket) -> str:
    buf = b""
    while not buf.endswith(b"\0") and len(buf) < 4096:
        part = sock.recv(4096)
        if not part:
            break
        buf += part
    return buf.rstrip(b"\0").decode(errors="ignore").strip()


def scan(data: bytes) -> str:
    """Malware scan via clamd INSTREAM. Returns clean|infected|skipped. `none` adapter = skipped (dev only).

    Only an explicit "stream: OK" counts as clean. Any other reply (size limit exceeded, clamd error, empty or
    truncated reply) and any connection failure raise ScannerUnavailable, so an upload is never stored unscanned."""
    s = get_settings()
    if s.malware_scanner == "none":
        return "skipped"
    try:
        with socket.create_connection((s.clamav_host, s.clamav_port), timeout=30) as sock:
            sock.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 8192):
                chunk = data[i:i + 8192]
                sock.sendall(struct.pack("!L", len(chunk)) + chunk)
            sock.sendall(struct.pack("!L", 0))
            reply = _clamd_reply(sock)
    except OSError as e:
        log.error("Malware scanner unreachable at %s:%s: %s", s.clamav_host, s.clamav_port, e)
        raise ScannerUnavailable("Upload could not be scanned right now; try again later") from e
    if reply.endswith("FOUND"):
        log.warning("Malware scanner rejected an upload: %s", reply)
        return "infected"
    if reply.endswith("OK") and "ERROR" not in reply:
        return "clean"
    log.error("Malware scanner gave no verdict: %r", reply[:200])
    raise ScannerUnavailable("Upload could not be scanned right now; try again later")
