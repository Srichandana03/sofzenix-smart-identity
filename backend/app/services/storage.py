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
import zlib
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.services.memory import HEAVY_WORK, release

log = logging.getLogger("sofzenix.storage")
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000
# Client visiting card scans are OCR'd at full decoded size (4 bytes per pixel for transparent PNGs) next to the OCR
# model; above this the reading would not fit in Render Free's 512 MB. A card scanned at 600 DPI is ~2.6 MP and a
# 16 MP phone photo (4608 x 3456) still fits.
CARD_MAX_PIXELS = 17_000_000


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
def _sig(asset_id: str, exp: int, scope: str | None = None) -> str:
    msg = f"media:{asset_id}:{exp}" + (f":{scope}" if scope else "")
    return hmac.new(get_settings().secret_key.encode(), msg.encode(), hashlib.sha256).hexdigest()[:32]


def signed_url(asset_id, key: str | None = None, mime: str | None = None, seconds: int | None = None,
               scope: str | None = None) -> str:
    """Short-lived link to a stored file. `scope` (signed, so it cannot be changed) marks links whose use the media
    route checks again on every request, e.g. "public" brochure links that stop working once the brochure is no
    longer part of the client's live published version."""
    s = get_settings()
    exp = int(time.time()) + (seconds or s.signed_url_seconds)
    if scope:
        return f"{s.api_prefix}/media/{asset_id}?exp={exp}&scope={scope}&sig={_sig(str(asset_id), exp, scope)}"
    if s.storage_backend == "s3" and key:
        params = {"Bucket": s.s3_bucket, "Key": key}
        if mime:
            params["ResponseContentType"] = mime
        return _s3_client(public=True).generate_presigned_url("get_object", Params=params,
                                                             ExpiresIn=seconds or s.signed_url_seconds)
    return f"{s.api_prefix}/media/{asset_id}?exp={exp}&sig={_sig(str(asset_id), exp)}"


def verify_signature(asset_id: str, exp: int, sig: str, scope: str | None = None) -> bool:
    return exp >= int(time.time()) and hmac.compare_digest(_sig(asset_id, exp, scope), sig or "")


BROCHURE_EXT = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg"}


def brochure_filename(name: str | None, mime: str) -> str:
    """Display/download name: the uploaded name without any folder part, control or path characters, at most 100
    characters, with the extension of the REAL type (a PDF called "x.exe" becomes "x.pdf")."""
    import re
    import unicodedata

    base = unicodedata.normalize("NFKC", (name or "").replace("\\", "/").rsplit("/", 1)[-1])
    stem = base.rsplit(".", 1)[0] if "." in base else base
    stem = re.sub(r"[^\w\-.()&+, ]+", "_", stem).strip(" ._")[:100].strip(" ._")
    return f"{stem or 'brochure'}.{BROCHURE_EXT[mime]}"


def content_disposition(kind: str, filename: str) -> str:
    """RFC 6266 header with an ASCII fallback and the UTF-8 name (both quoted/encoded, never raw user input)."""
    from urllib.parse import quote

    ascii_name = filename.encode("ascii", "ignore").decode().replace('"', "").replace("\\", "") or "brochure"
    return f'{kind}; filename="{ascii_name}"; filename*=UTF-8\'\'{quote(filename, safe="")}'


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


# ------------------------------------------------------------------ client profile photographs (digital profile only)
PHOTO_FORMATS = {"PNG", "JPEG", "MPO"}  # MPO = multi-picture JPEG written by many phone cameras
PHOTO_MAX_PIXELS = 25_000_000  # JPEG: e.g. 6000 x 4000; decoded at 1/2..1/8 scale, so memory stays small
PHOTO_PNG_MAX_PIXELS = 16_000_000  # PNG is always decoded at full size (4 bytes/pixel): keep the peak near 100 MB
PHOTO_MAX_SIDE = 800  # stored longest side: the profile circle needs <= 432 px (144 px on 3x screens); small in the DB
PHOTO_JPEG_QUALITY = 88
_PHOTO_LOCK = HEAVY_WORK  # one heavy job at a time (photos, OCR, brochures): their memory peaks never stack
_ORIENT = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180, 4: Image.Transpose.FLIP_TOP_BOTTOM,
           5: Image.Transpose.TRANSPOSE, 6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
           8: Image.Transpose.ROTATE_90}  # EXIF orientation -> operation (as ImageOps.exif_transpose)


def _too_large(limit: int) -> InvalidUpload:
    return InvalidUpload(f"The photograph's dimensions are too large (maximum {limit // 1_000_000} megapixels). "
                         "Please use a smaller image.")


def process_profile_photo(data: bytes, max_side: int = PHOTO_MAX_SIDE) -> tuple[bytes, str, int, int]:
    """Validate and optimise a client's personal photograph for the public digital profile.

    The real format is read from the content (PNG or JPG/JPEG; the file name and declared type are ignored; SVG, GIF,
    WEBP, executables and anything else are refused). The pixel count is checked from the header before decoding
    (decompression bombs). Memory (Render Free has 512 MB, shared with the OCR model): JPEGs are decoded at a reduced
    scale, the decoded image is shrunk by an integer box filter straight away so no other full-size copy is made, and
    photos are processed one at a time. The camera orientation is applied, the image is scaled down (never up, aspect
    ratio kept) to PHOTO_MAX_SIDE and re-encoded without any metadata (EXIF, GPS, text chunks). Colours are kept: no
    filters, no background removal; an RGB image keeps its ICC colour profile. Photos with real transparency stay PNG;
    everything else becomes JPEG."""
    with _PHOTO_LOCK:
        Image.MAX_IMAGE_PIXELS = PHOTO_MAX_PIXELS
        try:
            return _profile_photo(data, max_side)
        except InvalidUpload:
            raise
        except Image.DecompressionBombError as e:
            raise _too_large(PHOTO_MAX_PIXELS) from e
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
            raise InvalidUpload("This file is not a valid image or is damaged. Please upload a PNG, JPG or JPEG "
                                "photograph.") from e
        finally:
            Image.MAX_IMAGE_PIXELS = MAX_PIXELS
            release()


def _profile_photo(data: bytes, max_side: int = PHOTO_MAX_SIDE) -> tuple[bytes, str, int, int]:
    with Image.open(io.BytesIO(data)) as src:
        if src.format not in PHOTO_FORMATS:
            raise InvalidUpload("Unsupported file type. Please upload a PNG, JPG or JPEG photograph.")
        limit = PHOTO_PNG_MAX_PIXELS if src.format == "PNG" else PHOTO_MAX_PIXELS
        if src.width * src.height > limit:
            raise _too_large(limit)
        orientation = src.getexif().get(0x0112, 1)
        icc = src.info.get("icc_profile") if src.mode in ("RGB", "RGBA", "RGBX") else None
        has_alpha = src.mode in ("RGBA", "LA", "PA") or "transparency" in src.info
        if src.format != "PNG":
            src.draft("RGB", (max_side, max_side))  # DCT scaling: decode at 1/2, 1/4 or 1/8 size
        src.load()
        im = src
        if im.mode not in ("RGB", "RGBA", "L", "LA"):  # palette, 16-bit, CMYK, 1-bit: reduce() needs a plain mode
            im = im.convert("RGBA" if has_alpha else "RGB")
        factor = max(im.size) // max_side
        if factor > 1:  # box filter to >= the target size; the Lanczos step below sets the final size
            if im.mode in ("RGBA", "LA"):  # Image.reduce would make a full-size premultiplied copy: go band by band
                im = Image.merge(im.mode, [im.getchannel(i).reduce(factor) for i in range(len(im.mode))])
            else:
                im = im.reduce(factor)
        im = im.convert("RGBA" if has_alpha else "RGB") if im.mode not in ("RGB", "RGBA") or \
            (im.mode == "RGBA") != has_alpha else im
        if has_alpha and im.getchannel("A").getextrema()[0] == 255:
            im, has_alpha = im.convert("RGB"), False  # alpha channel present but fully opaque
        im.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        if orientation in _ORIENT:
            im = im.transpose(_ORIENT[orientation])
    clean = Image.new(im.mode, im.size)  # fresh image: no metadata carried over
    clean.paste(im)
    out = io.BytesIO()
    extra = {"icc_profile": icc} if icc else {}
    if has_alpha:
        clean.save(out, "PNG", optimize=True, **extra)
        mime = "image/png"
    else:
        clean.save(out, "JPEG", quality=PHOTO_JPEG_QUALITY, optimize=True, progressive=True, **extra)
        mime = "image/jpeg"
    return out.getvalue(), mime, clean.width, clean.height


PHOTO_SOURCE_MAX_SIDE = 1600  # the kept original (for later re-cropping): enough detail to zoom in 2x on the circle
PHOTO_CROP_SIDE = 800  # the published (cropped, square) photograph


def crop_profile_photo(source: bytes, x: float, y: float, size: float) -> tuple[bytes, str, int, int]:
    """Cut the square the administrator chose (original's pixels; it may reach past the edges) out of a stored
    photograph. Nothing else changes: no face detection, filters, retouching or background change. Area outside the
    photograph stays transparent (PNG); otherwise the result is a JPEG like other photographs. Scaled down to
    PHOTO_CROP_SIDE when larger, never up."""
    with _PHOTO_LOCK:
        try:
            with Image.open(io.BytesIO(source)) as src:
                src.load()
                im = src.convert("RGBA" if src.mode in ("RGBA", "LA", "PA") else "RGB")
            box = (round(x), round(y), round(x + size), round(y + size))
            inside = box[0] >= 0 and box[1] >= 0 and box[2] <= im.width and box[3] <= im.height
            if inside:
                out_im = im.crop(box)
            else:
                out_im = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (0, 0, 0, 0))
                out_im.paste(im.convert("RGBA"), (-box[0], -box[1]))
            if out_im.width > PHOTO_CROP_SIDE:
                out_im = out_im.resize((PHOTO_CROP_SIDE, PHOTO_CROP_SIDE), Image.Resampling.LANCZOS)
            del im
            buf = io.BytesIO()
            if out_im.mode == "RGBA":
                out_im.save(buf, "PNG", optimize=True)
                mime = "image/png"
            else:
                out_im.save(buf, "JPEG", quality=PHOTO_JPEG_QUALITY, optimize=True, progressive=True)
                mime = "image/jpeg"
            return buf.getvalue(), mime, out_im.width, out_im.height
        finally:
            release()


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
            if im.width * im.height > CARD_MAX_PIXELS:
                raise InvalidUpload(f"The card image is too large (maximum {CARD_MAX_PIXELS // 1_000_000} megapixels, "
                                    "for example 4800 x 3500 pixels). Please upload a smaller scan; 600 DPI is "
                                    "plenty for reading a visiting card.")
        # Complete integrity check without decoding the image into memory.
        return png_scan(data, CARD_MAX_PIXELS)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError) as e:
        raise InvalidUpload("File is not a valid PNG image") from e


_PNG_CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
_ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))


def png_scan(data: bytes, max_pixels: int, damaged: str = "The PNG file is damaged or incomplete") -> tuple[int, int]:
    """Verify a PNG completely without decoding it into an image: every chunk's CRC, the header, the compressed image
    data (inflated in 1 MB pieces and discarded, so memory stays flat; a zlib bomb is stopped at the expected size),
    the exact decompressed size the header implies, valid row filter bytes and a final IEND chunk. Returns
    (width, height). This is what decoding would check, without the 4 bytes per pixel decoding would cost."""
    if not data.startswith(PNG_SIGNATURE):
        raise InvalidUpload(damaged)
    pos, size, z, total, expected, stride, done = 8, len(data), zlib.decompressobj(), 0, None, 0, False
    width = height = 0
    while pos + 12 <= size:
        length, ctype = struct.unpack(">I4s", data[pos:pos + 8])
        end = pos + 12 + length
        if end > size:
            raise InvalidUpload(damaged)
        body = data[pos + 8:pos + 8 + length]
        if zlib.crc32(ctype + body) & 0xFFFFFFFF != struct.unpack(">I", data[end - 4:end])[0]:
            raise InvalidUpload(damaged)
        if expected is None:
            if ctype != b"IHDR" or length != 13:
                raise InvalidUpload(damaged)
            width, height, depth, colour, comp, filt, interlace = struct.unpack(">IIBBBBB", body)
            if not width or not height or colour not in _PNG_CHANNELS or comp or filt or interlace > 1:
                raise InvalidUpload(damaged)
            if width * height > max_pixels:
                raise InvalidUpload(f"Image is too large (max {max_pixels // 1_000_000} megapixels)")
            bpp = depth * _PNG_CHANNELS[colour]
            if interlace:
                expected = 0
                for x0, y0, dx, dy in _ADAM7:
                    pw, ph = (width - x0 + dx - 1) // dx, (height - y0 + dy - 1) // dy
                    if pw and ph:
                        expected += ph * ((pw * bpp + 7) // 8 + 1)
            else:
                stride = (width * bpp + 7) // 8 + 1
                expected = height * stride
        elif ctype == b"IDAT":
            buf = body
            while buf:
                out = z.decompress(buf, 1 << 20)
                # each row starts with a filter type byte 0..4
                if stride and any(out[i] > 4 for i in range((-total) % stride, len(out), stride)):
                    raise InvalidUpload(damaged)
                total += len(out)
                if total > expected:
                    raise InvalidUpload(damaged)
                buf = z.unconsumed_tail
        elif ctype == b"IEND":
            done = end == size
            break
        pos = end
    if not done or not z.eof or total != expected:
        raise InvalidUpload(damaged)
    return width, height


# ------------------------------------------------------------------ company brochures (digital profile only)
BROCHURE_IMAGE_MAX_PIXELS = 40_000_000  # e.g. 8000 x 5000; checked from the header, never decoded at full size
BROCHURE_PDF_MAX_PAGES = 300
BROCHURE_TYPES = "PDF, PNG, JPG or JPEG"
# Active content a brochure must not carry: scripts, launch actions, attached/embedded files, embedded media, XFA
# forms, form submission. Normal links (/URI), "open at page" views (/OpenAction with /GoTo) and plain form fields
# are fine: every action dictionary in the document is still checked by its type below.
BROCHURE_PDF_FORBIDDEN_KEYS = {"/JavaScript", "/JS", "/Launch", "/EmbeddedFile", "/EmbeddedFiles", "/RichMedia",
                               "/XFA"}


def validate_brochure(data: bytes) -> tuple[str, int | None, int | None, int | None]:
    """Check a company brochure that is stored and served exactly as uploaded (nothing is compressed, converted,
    recoloured or re-encoded). The type comes from the content, never from the file name. PDFs are parsed
    structurally; PNG and JPEG images are verified without full-size decoding. Returns (mime, width, height, pages).
    This is validation, not a malware guarantee."""
    if data.startswith(b"%PDF-"):
        return "application/pdf", None, None, _brochure_pdf(data)
    if data.startswith(PNG_SIGNATURE):
        try:
            with Image.open(io.BytesIO(data)) as im:
                if im.format != "PNG":
                    raise InvalidUpload("This image is damaged. Please upload a valid PNG, JPG or JPEG brochure.")
        except Image.DecompressionBombError as e:
            raise _brochure_too_large() from e
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
            raise InvalidUpload("This image is damaged. Please upload a valid PNG, JPG or JPEG brochure.") from e
        w, h = struct.unpack(">II", data[16:24])
        if w * h > BROCHURE_IMAGE_MAX_PIXELS:
            raise _brochure_too_large()
        w, h = png_scan(data, BROCHURE_IMAGE_MAX_PIXELS,
                        "This image is damaged or incomplete. Please upload a valid PNG, JPG or JPEG brochure.")
        return "image/png", w, h, None
    if data.startswith(b"\xff\xd8\xff"):
        return ("image/jpeg", *_brochure_jpeg(data), None)
    raise InvalidUpload(f"Unsupported file type. Please upload the brochure as a {BROCHURE_TYPES} file.")


def _brochure_jpeg(data: bytes) -> tuple[int, int]:
    damaged = "This image is damaged or incomplete. Please upload a valid PNG, JPG or JPEG brochure."
    with HEAVY_WORK:
        try:
            with Image.open(io.BytesIO(data)) as im:
                if im.format not in ("JPEG", "MPO"):
                    raise InvalidUpload(damaged)
                w, h = im.size
                if w * h > BROCHURE_IMAGE_MAX_PIXELS:
                    raise _brochure_too_large()
                im.draft("RGB", (max(1, w // 8), max(1, h // 8)))  # full decode of every block at 1/8 scale
                im.load()
                return w, h
        except InvalidUpload:
            raise
        except Image.DecompressionBombError as e:
            raise _brochure_too_large() from e
        except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as e:
            raise InvalidUpload(damaged) from e
        finally:
            release()


def _brochure_too_large() -> InvalidUpload:
    return InvalidUpload("The brochure image's dimensions are too large (maximum "
                         f"{BROCHURE_IMAGE_MAX_PIXELS // 1_000_000} megapixels). Please upload a smaller image.")


def _brochure_pdf(data: bytes) -> int:
    from pypdf import PdfReader

    damaged = "This PDF is damaged or is not a valid PDF file. Please export the brochure again and upload it."
    if b"%%EOF" not in data[-4096:]:
        raise InvalidUpload(damaged)
    with HEAVY_WORK:
        try:
            reader = PdfReader(io.BytesIO(data), strict=False)
            if reader.is_encrypted:
                raise InvalidUpload("This PDF is password-protected or encrypted and cannot be checked safely. "
                                    "Please upload a brochure without a password or restrictions.")
            _walk_pdf(reader, BROCHURE_PDF_FORBIDDEN_KEYS,
                      "This PDF contains scripts, attachments, embedded media or automatic actions, which are not "
                      "allowed for safety. Please export the brochure again as a standard PDF (for example with "
                      "\"Save as PDF\" or \"Print to PDF\").")
            pages = len(reader.pages)
            if pages < 1:
                raise InvalidUpload("This PDF has no pages.")
            if pages > BROCHURE_PDF_MAX_PAGES:
                raise InvalidUpload(f"This PDF has more than {BROCHURE_PDF_MAX_PAGES} pages.")
            return pages
        except InvalidUpload:
            raise
        except Exception as e:  # noqa: BLE001 - any parser failure means we cannot vouch for the file
            raise InvalidUpload(damaged) from e
        finally:
            release()


def _walk_pdf(reader, forbidden_keys: set[str], message: str) -> None:
    """Every object reachable from the trailer (object streams included): forbidden keys and action types."""
    from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject, NameObject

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
            raise InvalidUpload("The PDF is too complex to check.")
        if isinstance(obj, DictionaryObject):
            for k, v in obj.items():
                if k in forbidden_keys or (k == "/S" and isinstance(v, NameObject) and v in PDF_FORBIDDEN_ACTIONS):
                    raise InvalidUpload(message)
                stack.append(v)
        elif isinstance(obj, ArrayObject):
            stack.extend(obj)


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
