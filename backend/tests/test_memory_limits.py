"""Memory safety on Render Free (512 MB per service), measured in docs/DEVELOPMENT_PROGRESS.md (2026-12-12).

Card scans above CARD_MAX_PIXELS are refused at upload (OCR of a 40 MP transparent PNG next to the OCR model was
OOM-killed in a 512 MB container) and a larger card stored earlier falls back to manual entry instead of crashing.
OCR runs one job at a time under memory.HEAVY_WORK and returns freed memory to the OS afterwards."""
import io

from PIL import Image

from app.db.session import SessionLocal
from app.models import MediaAsset
from app.services import memory, ocr, storage
from tests.conftest import API
from tests.test_profile_photo import png_header_only
from tests.test_revised_scope import revised  # noqa: F401 - fixture


def big_png(w, h) -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (w, h), (12, 12, 12)).save(b, "PNG")
    return b.getvalue()


def test_card_scans_above_the_limit_are_refused_with_a_clear_message(client, revised, admin):  # noqa: F811
    r = client.post(f"{API}/admin/identities/card-images", data={"side": "front"},
                    files={"file": ("huge.png", png_header_only(6000, 4000), "image/png")}, headers=admin.headers)
    assert r.status_code == 422 and "too large (maximum 17 megapixels" in r.json()["detail"]
    ok = client.post(f"{API}/admin/identities/card-images", data={"side": "front"},
                     files={"file": ("phone.png", big_png(4608, 3456), "image/png")}, headers=admin.headers)
    assert ok.status_code == 201, ok.text  # a 16 MP phone photo of a card is still accepted


def test_an_oversized_card_stored_earlier_falls_back_to_manual_entry(client, revised, admin):  # noqa: F811
    data = big_png(5200, 3400)  # 17.7 MP: accepted before the limit existed
    key = storage.save_bytes(storage.new_key("media/card_front", "png"), data, "image/png")
    with SessionLocal() as db:
        a = MediaAsset(owner_id=admin.user.id, kind="card_front", storage_key=key, mime="image/png", bytes=len(data),
                       width=5200, height=3400, scan_status="skipped")
        db.add(a)
        db.commit()
        aid = str(a.id)
    r = client.post(f"{API}/admin/identities/extract", json={"front_asset_id": aid}, headers=admin.headers)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False and "too large to read automatically" in body["error"] and body["fields"] == {}


def test_heavy_work_lock_is_shared_and_release_is_safe():
    assert storage._PHOTO_LOCK is memory.HEAVY_WORK
    assert ocr.HEAVY_WORK is memory.HEAVY_WORK
    with memory.HEAVY_WORK, memory.HEAVY_WORK:  # re-entrant: nested heavy helpers never deadlock
        memory.release()
    assert ocr.DET_MAX_SIDE == 960
