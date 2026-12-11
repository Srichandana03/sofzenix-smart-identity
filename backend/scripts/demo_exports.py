"""Client demonstration pack (development only): downloads Mahesh's Signature card and the Rohan Iyer resume card
through the running API's real export endpoints, verifies every file and writes a manifest.

Usage (backend on :8000 seeded with `python -m app.seed --demo`):
    python -m scripts.demo_exports [--out ../demo-exports] [--api http://localhost:8000/api/v1]

Verification uses the exported files themselves: PDF page boxes (pypdf), 300 DPI rasters (pdfium), QR decoding
(zxing-cpp, independent of the segno encoder) and WCAG contrast between QR modules and their background.
"""
import argparse
import io
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pypdfium2
import zxingcpp
from PIL import Image, ImageDraw
from pypdf import PdfReader

from app.core.config import get_settings
from app.seed import DEMO_PASSWORD
from app.services import qr as qrsvc
from app.services import templates as tpl

MM = 72 / 25.4
# Client deliverables: the locked "Original Black & Gold PVC Card" design of each cardholder.
CARDS = [
    {"email": "mahesh.demo@sofzenix.local", "slug": "gorantla-mahesh", "prefix": "mahesh",
     "design": "Original black & gold PVC card", "qr_file": "mahesh-qr-code"},
    {"email": "rohan.iyer@example.com", "slug": "rohan-iyer-demo06", "prefix": "employee",
     "design": "Original black & gold resume card", "qr_file": "employee-qr-code"},
]
EXPORTS = (("print_pdf", "pvc-print-ready.pdf"), ("bleed_pdf", "pvc-print-ready-bleed.pdf"),
           ("png_front", "card-front.png"), ("png_back", "card-back.png"))
REFERENCES = Path(__file__).resolve().parents[2] / "references"


def _pdf_report(data: bytes) -> dict:
    r = PdfReader(io.BytesIO(data))
    pages = []
    for i, pg in enumerate(r.pages):
        trim = pg.trimbox
        pages.append({"media_mm": [round(float(pg.mediabox.width) / MM, 2), round(float(pg.mediabox.height) / MM, 2)],
                      "trim_mm": [round(float(trim.width) / MM, 2), round(float(trim.height) / MM, 2)],
                      "decoded": [b.text for b in zxingcpp.read_barcodes(
                          pypdfium2.PdfDocument(data)[i].render(scale=300 / 72).to_pil().convert("L"))]})
    return {"pages": len(r.pages), "page_detail": pages}


def _png_report(data: bytes) -> dict:
    im = Image.open(io.BytesIO(data))
    dpi = im.info.get("dpi", (0, 0))
    return {"px": list(im.size), "dpi": [round(float(d)) for d in dpi],
            "mm": [round(im.size[0] / float(dpi[0] or 300) * 25.4, 2), round(im.size[1] / float(dpi[1] or 300) * 25.4, 2)],
            "decoded": [b.text for b in zxingcpp.read_barcodes(im.convert("L"))]}


def _qr_contrast(layout: dict) -> float | None:
    for e in layout["back"]["elements"] + layout["front"]["elements"]:
        if e["type"] == "qr":
            return round(tpl.contrast(e.get("dark", "#111111"), e.get("light", "#ffffff")), 2)
    return None


def _comparison(ref: Path, ours: Path, out: Path, box: tuple[int, int, int, int]) -> None:
    """Reference photo (card area, perspective not corrected) beside the exported 300 DPI render."""
    r = Image.open(ref).convert("RGB").crop(box).resize((1011, 638))
    o = Image.open(ours).convert("RGB").resize((1011, 638))
    sheet = Image.new("RGB", (1011 * 2 + 40, 638 + 50), "white")
    sheet.paste(r, (0, 50))
    sheet.paste(o, (1051, 50))
    d = ImageDraw.Draw(sheet)
    d.text((10, 15), "Client reference (photo)", fill="black")
    d.text((1061, 15), "Generated print file (300 DPI export)", fill="black")
    sheet.save(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "demo-exports"))
    ap.add_argument("--api", default="http://localhost:8000/api/v1")
    args = ap.parse_args()
    if get_settings().is_production:
        raise SystemExit("Not available in production")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest: dict = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "api": args.api, "cards": []}
    for card in CARDS:
        with httpx.Client(base_url=args.api, timeout=60) as c:
            r = c.post("/auth/login", json={"email": card["email"], "password": DEMO_PASSWORD})
            r.raise_for_status()
            prof = next(p for p in c.get("/profiles").json() if p["slug"] == card["slug"])
            qr = next(q for q in c.get(f"/profiles/{prof['id']}/qr-codes").json() if q["status"] == "active")
            entry = {"profile": card["slug"], "qr_url": qr["url"], "qr_url_problem": qrsvc.url_problem(qr["url"]),
                     "files": {}}
            for fmt in ("png", "svg"):
                data = c.get(f"/qr-codes/{qr['id']}/download", params={"fmt": fmt}).content
                name = f"{card['qr_file']}.{fmt}"
                (out / name).write_bytes(data)
                entry["files"][name] = _png_report(data) if fmt == "png" else {"bytes": len(data)}
            designs = {d["name"]: d for d in c.get("/designs").json()}
            d = c.get(f"/designs/{designs[card['design']]['id']}").json()
            entry["design"] = {"name": card["design"], "id": d["id"], "template": d["template"]["name"],
                               "qr_style": d["layout"]["settings"]["qr_style"], "qr_contrast": _qr_contrast(d["layout"]),
                               "warnings": d["layout"]["warnings"]}
            for kind, suffix in EXPORTS:
                resp = c.get(f"/designs/{d['id']}/export", params={"kind": kind})
                resp.raise_for_status()
                name = f"{card['prefix']}-{suffix}"
                (out / name).write_bytes(resp.content)
                entry["files"][name] = _pdf_report(resp.content) if kind.endswith("pdf") else _png_report(resp.content)
            pub = c.get(f"/public/profiles/{card['slug']}/vcard")
            (out / f"{card['prefix']}.vcf").write_bytes(pub.content)
            if card["prefix"] == "employee":
                res = c.get(f"/public/profiles/{card['slug']}/resume")
                (out / "employee-digital-resume.pdf").write_bytes(res.content)
                entry["files"]["employee-digital-resume.pdf"] = {"pages": len(PdfReader(io.BytesIO(res.content)).pages)}
        manifest["cards"].append(entry)
    if (REFERENCES / "pvc-card-front.jpg").exists():
        _comparison(REFERENCES / "pvc-card-front.jpg", out / "mahesh-card-front.png",
                    out / "compare-front-reference-vs-generated.png", (95, 17, 871, 495))
        _comparison(REFERENCES / "pvc-card-back.jpg", out / "mahesh-card-back.png",
                    out / "compare-back-reference-vs-generated.png", (97, 66, 966, 614))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
