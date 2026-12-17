"""Read a client's visiting card: OCR of the uploaded PNG(s), QR codes printed on the card, and a conservative split of
the recognised lines into form fields for the administrator to review.

Engine: RapidOCR (Apache-2.0) running PaddleOCR PP-OCRv5 models on ONNX Runtime, fully offline (no paid or remote
API). Text detection + English recognition; about 1-3 s per card side on a laptop CPU, ~300 MB peak memory.

Rules
- Nothing is invented: every value returned is text that was recognised on the card. Fields that cannot be
  identified stay empty; unclassified lines are returned as "other" for the administrator to place or discard.
- Light (gold/white) text on black is supported: the image is flattened onto its own background, contrast-stretched
  and resized; when the first pass finds little text a second pass runs on an inverted greyscale version.
- A QR code found on the card is decoded and reported separately. It is never used as the client's new QR link.
"""
from __future__ import annotations

import io
import os
import re
from dataclasses import dataclass, field

from PIL import Image, ImageOps

from app.services.memory import HEAVY_WORK, release

ENGINE_NAME = "RapidOCR 3 / PP-OCRv5 (en, ONNX Runtime)"
MIN_SCORE = 0.5
_engine = None
# Inputs larger than this (longest side) are box-reduced right after decoding. Recognition always runs at <= 1600 px
# (_resize), so this only drops pixels the pipeline would discard anyway, before the full-size copies are made.
SHRINK_ABOVE = 3200
SHRINK_TO = 1600
# Text DETECTION runs on a copy whose longest side is at most this; memory grows with its pixel count (~230 MB per
# megapixel with the PP-OCRv6 detector, the largest single cost on a 512 MB server). Recognition still reads every
# found line from the full-resolution image, so the text itself is unaffected: on all reference cards the output
# (fields, lines, QR codes) is identical to detection at the previous size (up to 1600 px, small cards upscaled).
DET_MAX_SIDE = 960


class OCRUnavailable(RuntimeError):
    pass


@dataclass
class Line:
    text: str
    score: float
    x0: float
    y0: float
    x1: float
    y1: float
    side: str = "front"

    @property
    def height(self) -> float:
        return self.y1 - self.y0


@dataclass
class CardReading:
    lines: list[Line] = field(default_factory=list)
    qr_codes: list[dict] = field(default_factory=list)


def available() -> bool:
    try:
        import onnxruntime  # noqa: F401
        import rapidocr  # noqa: F401
        return True
    except Exception:  # noqa: BLE001 - missing wheel or blocked native library
        return False


def _get_engine():
    global _engine
    if _engine is None:
        try:
            from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR
        except Exception as e:  # noqa: BLE001
            raise OCRUnavailable("The OCR engine is not installed on this server") from e
        # Threads change speed only, never the result. ONNX Runtime would start one per CPU core of the HOST (a cloud
        # container sees many cores it may not use), each with its own scratch buffers.
        threads = max(1, min(int(os.environ.get("OCR_THREADS", "2")), os.cpu_count() or 1))
        _engine = RapidOCR(params={"Rec.lang_type": LangRec.EN, "Rec.ocr_version": OCRVersion.PPOCRV5,
                                   "Rec.model_type": ModelType.MOBILE, "Global.log_level": "error",
                                   "Det.limit_type": "max", "Det.limit_side_len": DET_MAX_SIDE,
                                   "EngineConfig.onnxruntime.intra_op_num_threads": threads,
                                   "EngineConfig.onnxruntime.inter_op_num_threads": 1})
    return _engine


# ------------------------------------------------------------------ preprocessing
def _flatten(im: Image.Image) -> Image.Image:
    """RGB without transparency. Transparent areas take the card's own background tone (dark cards stay dark)."""
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "PA", "P") or "transparency" in im.info:
        rgba = im.convert("RGBA")
        opaque = rgba.getchannel("A").point(lambda a: 255 if a > 128 else 0)
        lum = rgba.convert("L")
        hist = lum.histogram(mask=opaque)
        n = sum(hist) or 1
        mean = sum(i * c for i, c in enumerate(hist)) / n
        bg = (0, 0, 0) if mean < 128 or n == 1 else (255, 255, 255)
        base = Image.new("RGB", rgba.size, bg)
        base.paste(rgba, mask=rgba.getchannel("A"))
        return base
    return im.convert("RGB")


def _resize(im: Image.Image) -> Image.Image:
    long_side = max(im.size)
    target = 1600 if long_side > 2000 else 1200 if long_side < 900 else long_side
    if target != long_side:
        f = target / long_side
        im = im.resize((round(im.width * f), round(im.height * f)), Image.LANCZOS)
    return im


def is_dark(im: Image.Image) -> bool:
    from PIL import ImageStat
    return ImageStat.Stat(im.convert("L").resize((64, 64))).mean[0] < 110


def preprocess(im: Image.Image) -> list[Image.Image]:
    """Variants to try, best first: contrast-stretched colour, then (for dark cards) inverted greyscale so light
    text becomes dark text on white."""
    base = _resize(_flatten(im))
    out = [ImageOps.autocontrast(base, cutoff=1)]
    if is_dark(base):
        out.append(ImageOps.autocontrast(ImageOps.invert(base.convert("L")), cutoff=1).convert("RGB"))
    return out


# ------------------------------------------------------------------ recognition
def _run(img: Image.Image, side: str) -> list[Line]:
    import numpy as np

    res = _get_engine()(np.asarray(img))
    lines = []
    for box, text, score in zip(res.boxes if res.boxes is not None else [], res.txts or (), res.scores or (),
                                strict=False):
        text = " ".join(str(text).split())
        if not text or float(score) < MIN_SCORE:
            continue
        xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
        lines.append(Line(text, float(score), min(xs), min(ys), max(xs), max(ys), side))
    return lines


def _quality(lines: list[Line]) -> float:
    return sum(len(x.text) * x.score for x in lines)


def decode_qr(im: Image.Image) -> list[dict]:
    """QR codes printed on the card (normal and inverted gold-on-black). Returns text and pixel box."""
    import zxingcpp

    found: dict[str, dict] = {}
    g = _flatten(im).convert("L")
    for variant in (g, ImageOps.invert(g)):
        for r in zxingcpp.read_barcodes(variant):
            if r.text and r.text not in found:
                pts = [r.position.top_left, r.position.top_right, r.position.bottom_right, r.position.bottom_left]
                found[r.text] = {"text": r.text, "format": str(r.format).split(".")[-1],
                                 "box": (min(p.x for p in pts), min(p.y for p in pts),
                                         max(p.x for p in pts), max(p.y for p in pts))}
    return list(found.values())


def _shrink(im: Image.Image) -> Image.Image:
    """Integer box reduction of a very large scan straight after decoding (band by band for transparent images, so
    no full-size premultiplied copy is made). Scans up to SHRINK_ABOVE px are left exactly as they are."""
    factor = max(im.size) // SHRINK_TO
    if max(im.size) <= SHRINK_ABOVE or factor < 2:
        return im
    if im.mode in ("RGBA", "LA"):
        return Image.merge(im.mode, [im.getchannel(i).reduce(factor) for i in range(len(im.mode))])
    if im.mode in ("RGB", "L"):
        return im.reduce(factor)
    return im.convert("RGBA" if "transparency" in im.info else "RGB").reduce(factor)


def read_side(data: bytes, side: str) -> CardReading:
    # The whole side (decode, QR search, preprocessing, recognition) runs under HEAVY_WORK: one memory-heavy job at a
    # time across OCR, photo and brochure processing, so concurrent requests never stack their peaks.
    from app.services.storage import CARD_MAX_PIXELS

    with HEAVY_WORK:
        with Image.open(io.BytesIO(data)) as src:
            if src.width * src.height > CARD_MAX_PIXELS:  # e.g. a card stored before the upload limit existed
                raise OCRUnavailable(f"This card image is too large to read automatically (over "
                                     f"{CARD_MAX_PIXELS // 1_000_000} megapixels). Please enter the details manually "
                                     "or upload a smaller scan.")
            src.load()
            im = _shrink(src)
            qrs = decode_qr(im)
            variants = preprocess(im)
            scale = max(variants[0].size) / max(im.size)
            del im
        best = _run(variants[0], side)
        if len(best) < 3 and len(variants) > 1:
            alt = _run(variants[1], side)
            if _quality(alt) > _quality(best):
                best = alt
        del variants
    # drop "text" read inside a QR code's area (module patterns are sometimes taken for characters)
    boxes = [tuple(c * scale for c in q["box"]) for q in qrs]

    def inside(ln: Line) -> bool:
        cx, cy = (ln.x0 + ln.x1) / 2, (ln.y0 + ln.y1) / 2
        return any(b[0] - 4 <= cx <= b[2] + 4 and b[1] - 4 <= cy <= b[3] + 4 for b in boxes)

    lines = sorted((ln for ln in best if not inside(ln)), key=lambda ln: (round(ln.y0 / 12), ln.x0))
    return CardReading(lines, [{"side": side, "text": q["text"], "format": q["format"]} for q in qrs])


# ------------------------------------------------------------------ field parsing
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+\s?@\s?[A-Za-z0-9-]+(?:\s?\.\s?[A-Za-z0-9-]+)+")
URL = re.compile(r"(?:https?://)?(?:www\.)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?:/\S*)?|https?://\S+|"
                 r"\b[A-Za-z0-9-]{2,}\.(?:com|in|co\.in|org|net|io|co|biz|info|ai|tech|app|dev|shop|store|online)\b(?:/\S*)?",
                 re.I)
PHONE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
LABEL = re.compile(r"^\s*(?:m|mob|mobile|ph|phone|tel|t|cell|e|email|e-mail|w|web|website|a|add|addr|address|"
                   r"whatsapp|wa|office|off|fax)\s*[.:]\s*", re.I)
PIN = re.compile(r"\b\d{3}\s?\d{3}\b")
ADDRESS_WORDS = re.compile(
    r"\b(road|rd|street|st|lane|ln|nagar|colony|floor|flr|plot|sector|phase|building|bldg|tower|main|cross|layout|"
    r"block|near|opp|opposite|behind|avenue|ave|marg|chowk|complex|plaza|park|estate|district|dist|mandal|village|"
    r"city|state|india|telangana|andhra|pradesh|karnataka|tamil|nadu|maharashtra|kerala|delhi|hyderabad|bengaluru|"
    r"bangalore|chennai|mumbai|pune|vijayawada|visakhapatnam|vizag|guntur|suite|unit|no\.|h\.no|d\.no|flat)\b", re.I)
TITLE_WORDS = re.compile(
    r"\b(founder|co-?founder|ceo|cto|coo|cfo|cmo|md|managing|director|manager|engineer|consultant|partner|proprietor|"
    r"owner|executive|officer|head|lead|president|vice|vp|chairman|chairperson|developer|designer|architect|advocate|"
    r"physician|surgeon|dermatologist|dentist|analyst|associate|specialist|advisor|adviser|coordinator|accountant|chartered|principal|professor|"
    r"agent|representative|supervisor|administrator|admin|secretary|treasurer|trainer|coach|chief|senior|sr|junior|"
    r"jr|assistant|intern|sales|marketing|hr|operations)\b", re.I)
STRONG_COMPANY = re.compile(r"\b(pvt|private|ltd|limited|llp|inc|corp|corporation|company|co\.|gmbh|plc)\b", re.I)
HONORIFIC = re.compile(r"^\s*(dr|mr|mrs|ms|prof|er|ca|adv)\.?\s+[A-Z]", re.I)
COMPANY_WORDS = re.compile(
    r"\b(pvt|private|ltd|limited|llp|inc|corp|corporation|co|company|solutions|technologies|technology|tech|"
    r"enterprises?|industries|group|services|consultants?|consultancy|associates|agency|studio|labs?|systems|"
    r"global|international|traders|trading|exports?|infotech|software|hospitals?|clinic|academy|institute|foundation|"
    r"ventures|holdings|realty|builders|constructions?|motors|pharma|logistics|digital|media|creations|designs)\b",
    re.I)


def _digits(s: str) -> str:
    return re.sub(r"\D", "", s)


def _clean_phone(s: str) -> str:
    s = re.sub(r"[^\d+()\s-]", "", s).strip(" -")
    return re.sub(r"\s+", " ", s)


def parse_fields(lines: list[Line]) -> dict:
    """Assign recognised lines to fields. Returns {"fields": {...}, "other": [...]}; unmatched fields are None."""
    used: set[int] = set()
    fields: dict[str, str | None] = dict.fromkeys(
        ("full_name", "designation", "company_name", "mobile", "whatsapp", "email", "website", "office_address"))
    phones: list[str] = []
    for i, ln in enumerate(lines):
        t = LABEL.sub("", ln.text)
        m = EMAIL.search(t)
        if m and not fields["email"]:
            fields["email"] = re.sub(r"\s+", "", m.group(0)).strip(".").lower()
            used.add(i)
            continue
        u = URL.search(t)
        if u and "@" not in t:
            if not fields["website"]:
                fields["website"] = u.group(0).rstrip(".,;")
            used.add(i)
            continue
        found = [p for p in PHONE.findall(t) if 10 <= len(_digits(p)) <= 13]
        if found and len(_digits(t)) >= 0.6 * len(re.sub(r"\W", "", t) or "x"):
            for p in found:
                cp = _clean_phone(p)
                if re.search(r"whats\s?app|\bwa\b", ln.text, re.I) and not fields["whatsapp"]:
                    fields["whatsapp"] = cp
                else:
                    phones.append(cp)
            used.add(i)
    if phones:
        fields["mobile"] = phones[0]
    extra_phones = phones[1:]

    # address: lines with a PIN code or address words (and some digits or commas), joined in reading order
    addr = [i for i, ln in enumerate(lines) if i not in used and (
        PIN.search(ln.text) and not TITLE_WORDS.search(ln.text) or
        ADDRESS_WORDS.search(ln.text) and (re.search(r"\d|,", ln.text) or len(ln.text.split()) >= 3))]
    if addr:
        fields["office_address"] = ", ".join(LABEL.sub("", lines[i].text).strip(" ,") for i in addr)
        used.update(addr)

    rest = [i for i in range(len(lines)) if i not in used]
    words = lambda s: re.findall(r"[A-Za-z][A-Za-z.'&-]*", s)  # noqa: E731
    hits = lambda rx, t: len(rx.findall(t))  # noqa: E731

    def title_score(t: str) -> int:
        if HONORIFIC.match(t) or STRONG_COMPANY.search(t):
            return 0
        return hits(TITLE_WORDS, t) - hits(COMPANY_WORDS, t) + (1 if hits(TITLE_WORDS, t) else 0)

    scored = [(title_score(lines[i].text), -i, i) for i in rest]
    scored = [x for x in scored if x[0] > 0]
    if scored:
        i = max(scored)[2]
        fields["designation"] = lines[i].text
        used.add(i)
    domain = None
    for v in (fields["email"], fields["website"]):
        if v:
            domain = re.sub(r"^(?:https?://)?(?:www\.)?|.*@", "", v).split(".")[0].lower()
            break

    def company_score(t: str) -> int:
        if HONORIFIC.match(t):
            return 0
        squashed = re.sub(r"[^a-z]", "", t.lower())
        dom = 2 if domain and len(domain) > 3 and (domain in squashed or squashed and squashed in domain) else 0
        return 3 * hits(STRONG_COMPANY, t) + hits(COMPANY_WORDS, t) + dom - hits(TITLE_WORDS, t)

    scored = [(company_score(lines[i].text), -i, i) for i in rest if i not in used]
    scored = [x for x in scored if x[0] > 0]
    if scored:
        i = max(scored)[2]
        fields["company_name"] = lines[i].text
        used.add(i)
    # name: the most prominent remaining line that looks like a person's name (2-5 words, letters only)
    cands = [i for i in range(len(lines)) if i not in used and not re.search(r"\d|@", lines[i].text)
             and 1 <= len(words(lines[i].text)) <= 5 and len(lines[i].text) >= 3
             and not re.search(r"powered\s+by", lines[i].text, re.I)]
    if cands:
        best = max(cands, key=lambda i: (bool(HONORIFIC.match(lines[i].text)), lines[i].side == "front",
                                         not TITLE_WORDS.search(lines[i].text), lines[i].height, -i))
        if (len(words(lines[best].text)) >= 2 or lines[best].height >= max(x.height for x in lines) * 0.95) and \
                (HONORIFIC.match(lines[best].text) or not TITLE_WORDS.search(lines[best].text)):
            fields["full_name"] = lines[best].text
            used.add(best)
    other = [lines[i].text for i in range(len(lines)) if i not in used] + [f"Phone: {p}" for p in extra_phones]
    return {"fields": fields, "other": other}


def extract(front: bytes, back: bytes | None = None) -> dict:
    """Full reading of a card. Raises OCRUnavailable when the engine cannot run on this server."""
    sides = [("front", front)] + ([("back", back)] if back else [])
    lines: list[Line] = []
    qrs: list[dict] = []
    text_by_side = {}
    try:
        for side, data in sides:
            r = read_side(data, side)
            lines += r.lines
            qrs += r.qr_codes
            text_by_side[side] = "\n".join(ln.text for ln in r.lines)
    finally:
        release()  # hand the temporary image and tensor buffers back to the OS
    parsed = parse_fields(lines)
    raw = "\n\n".join(f"[{s}]\n{t}" for s, t in text_by_side.items() if t)
    return {"engine": ENGINE_NAME, "text": raw, "text_by_side": text_by_side,
            "lines": [{"text": ln.text, "score": round(ln.score, 3), "side": ln.side} for ln in lines],
            "fields": parsed["fields"], "other": parsed["other"], "qr_codes": qrs}


if __name__ == "__main__":  # python -m app.services.ocr [--warm | card.png ...]
    import json
    import sys

    if sys.argv[1:] == ["--warm"]:  # Docker build: download/verify the models once
        # The recognition model is fetched on first use, so read real text (a blank image would skip it).
        from PIL import Image as _I
        from PIL import ImageDraw, ImageFont
        im = _I.new("RGB", (640, 160), "white")
        ImageDraw.Draw(im).text((24, 40), "Sofzenix OCR", fill="black", font=ImageFont.load_default(48))
        got = " ".join(ln.text for ln in _run(im, "front"))
        if "Sofzenix" not in got:
            raise SystemExit(f"OCR warm-up failed: read {got!r}")
        print("OCR models ready:", ENGINE_NAME)
    else:
        files = [open(f, "rb").read() for f in sys.argv[1:3]]  # noqa: SIM115
        print(json.dumps(extract(*files), indent=2, ensure_ascii=False))
