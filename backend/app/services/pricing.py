"""Server-side pricing. Clients never send prices; every quote and order is computed here."""
from sqlalchemy.orm import Session

from app.models import Product, Setting

DEFAULT_COMMERCE = {"currency": "INR", "gst_percent": 18, "shipping_paise": 7900,
                    "free_shipping_min_subtotal_paise": 150000, "max_qty_per_item": 1000,
                    "seller_name": "Sofzenix", "seller_gstin": "", "seller_address": ""}
DEFAULT_BRANDING = {"allow_hide_brand": False}  # "Powered by Sofzenix" stays on cards unless an admin allows hiding
# Sofzenix company details used to pre-fill new digital visiting cards and resumes (company settings page).
DEFAULT_COMPANY = {"name": "", "website": "", "about": "", "email": "", "phone": "", "whatsapp": "", "address": "",
                   "maps_url": "", "logo_asset_id": ""}
DEFAULT_PRINT_PROFILE = {"bleed_mm": 3.0, "safe_mm": 3.0, "color_mode": "rgb", "vendor": "unassigned"}


def get_setting(db: Session, key: str, default: dict) -> dict:
    row = db.get(Setting, key)
    return {**default, **(row.value if row else {})}


def put_setting(db: Session, key: str, default: dict, value: dict) -> dict:
    merged = {**get_setting(db, key, default), **value}
    row = db.get(Setting, key)
    if row:
        row.value = merged
    else:
        db.add(Setting(key=key, value=merged))
    return merged


def unit_price(product: Product, qty: int) -> int:
    price = product.price_paise
    for t in sorted(product.tiers or [], key=lambda t: t["min_qty"]):
        if qty >= t["min_qty"]:
            price = t["unit_price_paise"]
    return price


def quote(db: Session, lines: list[tuple[Product, int]]) -> dict:
    c = get_setting(db, "commerce", DEFAULT_COMMERCE)
    out, subtotal, discount = [], 0, 0
    for product, qty in lines:
        unit = unit_price(product, qty)
        subtotal += product.price_paise * qty
        discount += (product.price_paise - unit) * qty
        out.append({"product_id": str(product.id), "product": product.name, "finish": product.finish,
                    "quantity": qty, "list_price_paise": product.price_paise, "unit_price_paise": unit,
                    "total_paise": unit * qty})
    net = subtotal - discount
    shipping = 0 if net >= c["free_shipping_min_subtotal_paise"] else c["shipping_paise"]
    tax = ((net + shipping) * c["gst_percent"] + 50) // 100  # integer round-half-up
    return {"lines": out, "subtotal_paise": subtotal, "discount_paise": discount, "shipping_paise": shipping,
            "tax_paise": tax, "gst_percent": c["gst_percent"], "total_paise": net + shipping + tax,
            "currency": c["currency"]}
