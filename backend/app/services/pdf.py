"""Print-ready rendering of card layouts with ReportLab (+ PNG via pdfium).

Outputs
- `card`  : 2 pages (front, back) at exact CR80 trim (85.60 x 53.98 mm, either orientation) for
            direct-to-card PVC printers (Evolis, Zebra, Fargo, Magicard) printing onto pre-cut cards.
- `bleed` : 2 pages at trim + bleed per side, TrimBox/BleedBox set, for sheet printing + die cutting.
- `sheet` : A4 imposition (8-up landscape / 10-up portrait) with perimeter crop marks; the back page
            mirrors columns so long-edge duplex printing aligns fronts and backs.
- `png`   : 300 DPI raster of front and back (from the card PDF) for vendors that want images.
Text uses embedded TrueType fonts, QR codes are vector paths, photos are embedded at native resolution.
`color_mode="cmyk"` converts vector colours with a naive RGB->CMYK formula; real ICC conversion needs the
print vendor's profile (open decision in SRS).
"""
import io
import threading
from collections.abc import Callable

from PIL import Image
from reportlab.lib.colors import CMYKColor, HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.services import storage

AssetLoader = Callable[[str], bytes | None]


def _color(hex_color: str, mode: str):
    if mode != "cmyk":
        return HexColor(hex_color)
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    k = 1 - max(r, g, b)
    if k >= 1:
        return CMYKColor(0, 0, 0, 1)
    return CMYKColor((1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k)


def _image_reader(data: bytes, el: dict) -> ImageReader:
    im = Image.open(io.BytesIO(data))
    im.load()
    if el["fit"] == "cover":
        target = el["w"] / el["h"]
        w, h = im.size
        if w / h > target:
            nw = int(h * target)
            im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = int(w / target)
            im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
    if im.mode not in ("RGB", "RGBA"):
        im = im.convert("RGBA" if "A" in im.mode else "RGB")
    return ImageReader(im)


def draw_side(c: canvas.Canvas, layout: dict, side_name: str, ox: float, oy: float, load_asset: AssetLoader, *,
              bleed: float, color_mode: str = "rgb") -> None:
    """Draw one side with the trim box's bottom-left corner at (ox, oy) points. `bleed` in mm (0 = trim only)."""
    side = layout[side_name]
    W, H = layout["width_mm"], layout["height_mm"]
    col = lambda h: _color(h, color_mode)  # noqa: E731

    def Y(y_mm: float) -> float:
        return oy + (H - y_mm) * mm

    b = bleed * mm
    c.saveState()
    clip = c.beginPath()
    clip.rect(ox - b, oy - b, W * mm + 2 * b, H * mm + 2 * b)
    c.clipPath(clip, stroke=0, fill=0)
    c.setFillColor(col(side["background"]))
    c.rect(ox - b, oy - b, W * mm + 2 * b, H * mm + 2 * b, stroke=0, fill=1)

    for el in side["elements"]:
        t = el["type"]
        if t == "rect":
            x0, y0, x1, y1 = el["x"], el["y"], el["x"] + el["w"], el["y"] + el["h"]
            if bleed and not el.get("r"):  # rects touching the trim edge run into the bleed
                x0 = x0 - bleed if x0 <= 0.01 else x0
                y0 = y0 - bleed if y0 <= 0.01 else y0
                x1 = x1 + bleed if x1 >= W - 0.01 else x1
                y1 = y1 + bleed if y1 >= H - 0.01 else y1
            c.setFillColor(col(el["fill"]))
            args = (ox + x0 * mm, Y(y1), (x1 - x0) * mm, (y1 - y0) * mm)
            if el.get("r"):
                c.roundRect(*args, el["r"] * mm, stroke=0, fill=1)
            else:
                c.rect(*args, stroke=0, fill=1)
        elif t == "poly":
            c.setFillColor(col(el["fill"]))
            path = c.beginPath()
            (x0, y0), *rest = el["points"]
            path.moveTo(ox + x0 * mm, Y(y0))
            for px, py in rest:
                path.lineTo(ox + px * mm, Y(py))
            path.close()
            c.drawPath(path, stroke=0, fill=1)
        elif t == "text":
            c.setFillColor(col(el["color"]))
            c.setFont(el["font"], el["size"])
            x, y = ox + el["x"] * mm, Y(el["y"])
            {"center": c.drawCentredString, "right": c.drawRightString}.get(el["align"], c.drawString)(x, y, el["text"])
        elif t == "image":
            data = load_asset(el["asset_id"])
            if not data:
                continue
            x, y, w, h = ox + el["x"] * mm, Y(el["y"] + el["h"]), el["w"] * mm, el["h"] * mm
            c.saveState()
            if el["shape"] in ("circle", "rounded"):
                p = c.beginPath()
                if el["shape"] == "circle":
                    p.circle(x + w / 2, y + h / 2, min(w, h) / 2)
                else:
                    p.roundRect(x, y, w, h, 1.5 * mm)
                c.clipPath(p, stroke=0, fill=0)
            c.drawImage(_image_reader(data, el), x, y, w, h, mask="auto",
                        preserveAspectRatio=el["fit"] == "contain", anchor="c")
            c.restoreState()
        elif t == "qr":
            rows, quiet = el["rows"], el.get("quiet", 4)
            n = len(rows)
            mod = el["size"] / (n + 2 * quiet)
            c.setFillColor(col(el.get("light", "#ffffff")))  # quiet zone + light modules
            c.rect(ox + el["x"] * mm, Y(el["y"] + el["size"]), el["size"] * mm, el["size"] * mm, stroke=0, fill=1)
            dark = el["dark"]
            near_black = max(int(dark[i:i + 2], 16) for i in (1, 3, 5)) < 0x30
            # rich black would misregister on fine modules: near-black prints as pure K
            c.setFillColor(CMYKColor(0, 0, 0, 1) if color_mode == "cmyk" and near_black else col(dark))
            p = c.beginPath()
            for r, row in enumerate(rows):  # merge horizontal runs
                ci = 0
                while ci < n:
                    if row[ci] == "1":
                        start = ci
                        while ci < n and row[ci] == "1":
                            ci += 1
                        mx, my = el["x"] + (quiet + start) * mod, el["y"] + (quiet + r) * mod
                        p.rect(ox + mx * mm, Y(my + mod), (ci - start) * mod * mm, mod * mm)
                    else:
                        ci += 1
            c.drawPath(p, stroke=0, fill=1)
    c.restoreState()


def default_loader(asset_keys: dict[str, str]) -> AssetLoader:
    def load(asset_id: str) -> bytes | None:
        key = asset_keys.get(asset_id)
        return storage.read_bytes(key) if key and storage.exists(key) else None
    return load


def _canvas(buf, size, title: str) -> canvas.Canvas:
    c = canvas.Canvas(buf, pagesize=size, pageCompression=1, initialFontName="vera-regular")
    c.setTitle(title)
    c.setAuthor("Sofzenix Smart Digital Identity")
    c.setCreator("Sofzenix print pipeline (ReportLab)")
    return c


def render_card(layout: dict, load_asset: AssetLoader, *, bleed: bool, title: str = "Card",
                watermark: str | None = None, color_mode: str = "rgb") -> bytes:
    from app.services.templates import register_fonts
    register_fonts()
    W, H = layout["width_mm"], layout["height_mm"]
    bl = layout.get("bleed_mm", 3.0) if bleed else 0.0
    pw, ph = (W + 2 * bl) * mm, (H + 2 * bl) * mm
    buf = io.BytesIO()
    c = _canvas(buf, (pw, ph), title)
    for side in ("front", "back"):
        trim = (bl * mm, bl * mm, bl * mm + W * mm, bl * mm + H * mm)
        c.setTrimBox(trim)
        c.setBleedBox((0, 0, pw, ph))
        c.setArtBox(trim)
        draw_side(c, layout, side, bl * mm, bl * mm, load_asset, bleed=bl, color_mode=color_mode)
        if watermark:
            c.saveState()
            c.setFillColor(HexColor("#dc2626"), alpha=0.35)
            c.setFont("vera-bold", 20)
            c.translate(pw / 2, ph / 2)
            c.rotate(20)
            c.drawCentredString(0, -7, watermark)
            c.restoreState()
        c.showPage()
    c.save()
    return buf.getvalue()


def render_sheet(layout: dict, load_asset: AssetLoader, *, title: str = "Imposition", color_mode: str = "rgb") -> bytes:
    from app.services.templates import register_fonts
    register_fonts()
    W, H, bl = layout["width_mm"], layout["height_mm"], layout.get("bleed_mm", 3.0)
    cw, ch = (W + 2 * bl) * mm, (H + 2 * bl) * mm
    pw, ph = A4
    cols, rows = int((pw - 20 * mm) // cw), int((ph - 30 * mm) // ch)
    mx, my = (pw - cols * cw) / 2, (ph - rows * ch) / 2
    buf = io.BytesIO()
    c = _canvas(buf, A4, title)
    for side in ("front", "back"):
        xs, ys = set(), set()
        for r in range(rows):
            for col_i in range(cols):
                cc = col_i if side == "front" else cols - 1 - col_i  # mirror for long-edge duplex
                x, y = mx + cc * cw + bl * mm, my + r * ch + bl * mm
                draw_side(c, layout, side, x, y, load_asset, bleed=bl, color_mode=color_mode)
                xs.update((x, x + W * mm))
                ys.update((y, y + H * mm))
        _perimeter_marks(c, sorted(xs), sorted(ys), mx, my, mx + cols * cw, my + rows * ch)
        c.setFont("vera-regular", 7)
        c.setFillColor(HexColor("#555555"))
        c.drawString(mx, my / 2, f"{title} - {side.upper()} - CR80 {W:.2f}x{H:.2f}mm - {bl:g}mm bleed - "
                                 f"{cols * rows}-up - print at 100% scale")
        c.showPage()
    c.save()
    return buf.getvalue()


def _perimeter_marks(c, xs, ys, left, bottom, right, top, gap=2 * mm, length=6 * mm) -> None:
    c.saveState()
    c.setStrokeColor(HexColor("#000000"))
    c.setLineWidth(0.25)
    for x in xs:
        c.line(x, bottom - gap - length, x, bottom - gap)
        c.line(x, top + gap, x, top + gap + length)
    for y in ys:
        c.line(left - gap - length, y, left - gap, y)
        c.line(right + gap, y, right + gap + length, y)
    c.restoreState()


# PDFium is not thread-safe: concurrent renders (FastAPI runs sync endpoints in a thread pool, e.g. the card preview
# loading front and back at once) crash the whole process. Every pypdfium2 call goes through this lock.
_PDFIUM_LOCK = threading.Lock()


def render_png(pdf_bytes: bytes, dpi: int = 300) -> list[bytes]:
    """Rasterise each page (front, back) of a card PDF to PNG at the given DPI."""
    import pypdfium2
    pages = []
    with _PDFIUM_LOCK:
        doc = pypdfium2.PdfDocument(pdf_bytes)
        try:
            for i in range(len(doc)):
                page = doc[i]
                pages.append(page.render(scale=dpi / 72).to_pil())
                page.close()
        finally:
            doc.close()
    out = []
    for img in pages:  # PNG encoding (Pillow) does not need the lock
        buf = io.BytesIO()
        img.save(buf, "PNG", dpi=(dpi, dpi))
        out.append(buf.getvalue())
    return out
