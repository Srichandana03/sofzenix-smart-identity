"""Seed specs for the ten launch templates (five visiting, five resume). Coordinates in mm, top-left origin.

Data keys: display_name title company email phone whatsapp website location skills years_label open_to_work
edu1 edu2 latest_role latest_org tagline url. Images: photo, logo.
"""
W, H = 85.60, 53.98  # landscape
PW, PH = 53.98, 85.60  # portrait

BRAND_L = {"t": "brand", "x": W - 3.2, "y": H - 3.6, "align": "right"}


def _qrbox(x, y, size=25):
    return {"t": "qr", "x": x, "y": y, "size": size}


SPECS = {
    # ------------------------------------------------------------------ visiting
    "classic": {
        "name": "Classic", "type": "visiting", "orientation": "landscape", "sort": 10,
        "description": "White front with a brand colour bar; QR on a coloured back.",
        "spec": {"orientation": "landscape", "defaults": {},
                 "front": {"background": "$bg", "elements": [
                     {"t": "rect", "x": 0, "y": 0, "w": 6, "h": H, "fill": "$primary"},
                     {"t": "image", "bind": "photo", "x": 61, "y": 7, "w": 19, "h": 19, "shape": "circle"},
                     {"t": "text", "bind": "display_name", "x": 11, "y": 15, "size": 13, "font": "bold",
                      "color": "$text", "max_w": 46, "label": "Name"},
                     {"t": "text", "bind": "title", "x": 11, "y": 21, "size": 8, "color": "$accent_ink", "max_w": 46,
                      "label": "Designation"},
                     {"t": "text", "bind": "company", "x": 11, "y": 26, "size": 7.5, "color": "$text", "max_w": 46,
                      "label": "Company"},
                     {"t": "rect", "x": 11, "y": 29.5, "w": 18, "h": 0.6, "fill": "$accent"},
                     {"t": "contacts", "x": 11, "y": 36, "step": 4.2, "max_w": 71, "size": 6.5, "limit": 4,
                      "color": "$text", "label_color": "$accent_ink"}]},
                 "back": {"background": "$primary", "elements": [
                     {"t": "image", "bind": "logo", "x": 7, "y": 7, "w": 28, "h": 12, "fit": "contain"},
                     {"t": "text", "bind": "display_name", "x": 7, "y": 27, "size": 11, "font": "bold",
                      "color": "$on_primary", "max_w": 44, "label": "Name"},
                     {"t": "text", "bind": "tagline_or_title", "x": 7, "y": 32.5, "size": 7, "color": "$on_primary",
                      "max_w": 44, "label": "Tagline"},
                     {"t": "text", "bind": "url", "x": 7, "y": 44, "size": 5.5, "min": 4.5, "color": "$on_primary",
                      "max_w": 44, "label": "URL"},
                     _qrbox(55.6, 12),
                     {"t": "text", "value": "Scan to connect", "x": 68.1, "y": 42.5, "size": 5.5, "align": "center",
                      "color": "$on_primary"},
                     {"t": "brand", "x": 7, "y": 49.5, "color": "$on_primary"}]}}},
    "modern": {
        "name": "Modern Bold", "type": "visiting", "orientation": "landscape", "sort": 20,
        "description": "Full-colour front with accent strip; large centred QR on the back.",
        "spec": {"orientation": "landscape", "defaults": {"primary_color": "#111827", "accent_color": "#c6a15b"},
                 "front": {"background": "$primary", "elements": [
                     {"t": "rect", "x": 0, "y": H - 7, "w": W, "h": 7, "fill": "$accent"},
                     {"t": "image", "bind": "photo", "x": 64, "y": 6, "w": 17, "h": 17, "shape": "circle"},
                     {"t": "text", "bind": "display_name", "x": 7, "y": 14, "size": 14, "font": "bold",
                      "color": "$on_primary", "max_w": 52, "label": "Name"},
                     {"t": "text", "bind": "title", "x": 7, "y": 20, "size": 8, "color": "$accent", "max_w": 52,
                      "label": "Designation"},
                     {"t": "text", "bind": "company", "x": 7, "y": 25, "size": 7, "font": "italic",
                      "color": "$on_primary", "max_w": 52, "label": "Company"},
                     {"t": "contacts", "x": 7, "y": 31.5, "step": 3.8, "max_w": 72, "size": 6.2, "limit": 3,
                      "color": "$on_primary", "label_color": "$accent"}]},
                 "back": {"background": "$bg", "elements": [
                     _qrbox(28.8, 5.5, 28),
                     {"t": "text", "bind": "tagline", "x": W / 2, "y": 40.5, "size": 7.5, "font": "bold",
                      "align": "center", "max_w": 76, "color": "$text", "label": "Tagline"},
                     {"t": "text", "value": "Scan to connect", "x": W / 2, "y": 40.5, "size": 7.5, "font": "bold",
                      "align": "center", "color": "$text", "if": "!tagline"},
                     {"t": "text", "bind": "url", "x": W / 2, "y": 45.5, "size": 6, "min": 4.5, "align": "center",
                      "max_w": 76, "color": "$primary", "label": "URL"},
                     {"t": "brand", "x": W / 2, "y": 50, "align": "center"}]}}},
    "minimal": {
        "name": "Minimal", "type": "visiting", "orientation": "landscape", "sort": 30,
        "description": "Centred typography with a split colour back.",
        "spec": {"orientation": "landscape", "defaults": {"font_family": "crimson"},
                 "front": {"background": "$bg", "elements": [
                     {"t": "text", "bind": "display_name", "x": W / 2, "y": 20, "size": 15, "font": "bold",
                      "align": "center", "max_w": 76, "color": "$text", "label": "Name"},
                     {"t": "text", "bind": "title", "x": W / 2, "y": 26.5, "size": 8.5, "align": "center",
                      "max_w": 76, "color": "$primary", "label": "Designation"},
                     {"t": "rect", "x": W / 2 - 8, "y": 30, "w": 16, "h": 0.5, "fill": "$accent"},
                     {"t": "text", "fmt": "{phone}", "x": W / 2, "y": 37.5, "size": 7, "align": "center",
                      "max_w": 76, "color": "$text", "if": "show_phone", "label": "Phone"},
                     {"t": "text", "bind": "email", "x": W / 2, "y": 42, "size": 7, "align": "center",
                      "max_w": 76, "color": "$text", "if": "show_email", "label": "Email"},
                     {"t": "text", "bind": "website", "x": W / 2, "y": 46.5, "size": 7, "align": "center",
                      "max_w": 76, "color": "$text", "if": "show_website", "label": "Website"}]},
                 "back": {"background": "$bg", "elements": [
                     {"t": "rect", "x": 0, "y": 0, "w": 42.8, "h": H, "fill": "$primary"},
                     {"t": "image", "bind": "logo", "x": 6, "y": 8, "w": 30, "h": 14, "fit": "contain"},
                     {"t": "text", "bind": "company", "x": 6, "y": 31, "size": 9, "font": "bold",
                      "color": "$on_primary", "max_w": 32, "label": "Company"},
                     {"t": "text", "bind": "tagline", "x": 6, "y": 37, "size": 6.5, "color": "$on_primary",
                      "max_w": 32, "label": "Tagline"},
                     {"t": "brand", "x": 6, "y": 49.5, "color": "$on_primary"},
                     _qrbox(50.6, 9, 28),
                     {"t": "text", "value": "Scan to save contact", "x": 64.6, "y": 45, "size": 5.5,
                      "align": "center", "max_w": 34, "color": "$text"}]}}},
    "corporate": {
        "name": "Corporate", "type": "visiting", "orientation": "landscape", "sort": 40,
        "description": "Logo-led design that follows company brand colours.",
        "spec": {"orientation": "landscape", "defaults": {"font_family": "vera"}, "use_company_brand": True,
                 "front": {"background": "$bg", "elements": [
                     {"t": "rect", "x": 0, "y": H - 4, "w": W, "h": 4, "fill": "$primary"},
                     {"t": "rect", "x": 0, "y": H - 5, "w": W, "h": 1, "fill": "$accent"},
                     {"t": "image", "bind": "logo", "x": 6, "y": 5, "w": 30, "h": 11, "fit": "contain"},
                     {"t": "text", "bind": "company", "x": 6, "y": 12, "size": 10, "font": "bold",
                      "color": "$primary", "max_w": 52, "if": "!logo", "label": "Company"},
                     {"t": "image", "bind": "photo", "x": 64, "y": 5, "w": 16, "h": 20, "shape": "rounded"},
                     {"t": "text", "bind": "display_name", "x": 6, "y": 26, "size": 12, "font": "bold",
                      "color": "$text", "max_w": 54, "label": "Name"},
                     {"t": "text", "bind": "title", "x": 6, "y": 31.5, "size": 7.5, "color": "$primary",
                      "max_w": 54, "label": "Designation"},
                     {"t": "contacts", "x": 6, "y": 37, "step": 3.6, "max_w": 74, "size": 6, "limit": 3,
                      "color": "$text", "label_color": "$accent_ink"}]},
                 "back": {"background": "$primary", "elements": [
                     {"t": "text", "bind": "company", "x": 7, "y": 14, "size": 11, "font": "bold",
                      "color": "$on_primary", "max_w": 44, "label": "Company"},
                     {"t": "text", "bind": "tagline", "x": 7, "y": 21, "size": 7, "color": "$on_primary",
                      "max_w": 44, "wrap": [3, 3.6], "label": "Tagline"},
                     {"t": "text", "bind": "url", "x": 7, "y": 44, "size": 5.5, "min": 4.5, "color": "$on_primary",
                      "max_w": 44, "label": "URL"},
                     {"t": "brand", "x": 7, "y": 49.5, "color": "$on_primary"},
                     _qrbox(55.6, 12)]}}},
    "vertical": {
        "name": "Vertical Elegance", "type": "visiting", "orientation": "portrait", "sort": 50,
        "description": "Portrait card with a photo medallion and gold accents.",
        "spec": {"orientation": "portrait", "defaults": {"primary_color": "#111827", "accent_color": "#c6a15b"},
                 "front": {"background": "$bg", "elements": [
                     {"t": "rect", "x": 0, "y": 0, "w": PW, "h": 30, "fill": "$primary"},
                     {"t": "image", "bind": "photo", "x": 15.99, "y": 18, "w": 22, "h": 22, "shape": "circle"},
                     {"t": "text", "bind": "company", "x": PW / 2, "y": 10, "size": 7, "font": "bold",
                      "align": "center", "max_w": 46, "color": "$accent", "label": "Company"},
                     {"t": "text", "bind": "display_name", "x": PW / 2, "y": 48, "size": 12, "font": "bold",
                      "align": "center", "max_w": 46, "color": "$text", "label": "Name"},
                     {"t": "text", "bind": "title", "x": PW / 2, "y": 53.5, "size": 7.5, "align": "center",
                      "max_w": 46, "color": "$accent_ink", "label": "Designation"},
                     {"t": "rect", "x": PW / 2 - 6, "y": 56.5, "w": 12, "h": 0.5, "fill": "$accent"},
                     {"t": "contacts", "x": 5, "y": 64, "step": 4, "max_w": 44, "size": 5.8, "limit": 4,
                      "color": "$text", "label_color": "$accent_ink"}]},
                 "back": {"background": "$primary", "elements": [
                     {"t": "image", "bind": "logo", "x": 11.99, "y": 7, "w": 30, "h": 12, "fit": "contain"},
                     _qrbox(11.99, 25, 30),
                     {"t": "text", "value": "Scan to connect", "x": PW / 2, "y": 63, "size": 6.5, "font": "bold",
                      "align": "center", "color": "$on_primary"},
                     {"t": "text", "bind": "url", "x": PW / 2, "y": 69, "size": 5, "min": 4.5, "align": "center",
                      "max_w": 46, "color": "$on_primary", "label": "URL"},
                     {"t": "brand", "x": PW / 2, "y": 81, "align": "center", "color": "$on_primary"}]}}},
    # ------------------------------------------------------------------ resume
    "resume_pro": {
        "name": "Resume Pro", "type": "resume", "orientation": "landscape", "sort": 60,
        "description": "Headline band, top skills and education with a resume QR.",
        "spec": {"orientation": "landscape", "defaults": {},
                 "front": {"background": "$bg", "elements": [
                     {"t": "rect", "x": 0, "y": 0, "w": W, "h": 17, "fill": "$primary"},
                     {"t": "image", "bind": "photo", "x": 69, "y": 3, "w": 13, "h": 13, "shape": "circle"},
                     {"t": "text", "bind": "display_name", "x": 5, "y": 8.8, "size": 12, "font": "bold",
                      "color": "$on_primary", "max_w": 60, "label": "Name"},
                     {"t": "text", "bind": "title", "x": 5, "y": 14, "size": 7, "color": "$on_primary", "max_w": 60,
                      "label": "Title"},
                     {"t": "text", "bind": "years_label", "x": 5, "y": 23.5, "size": 6.8, "font": "bold",
                      "color": "$text", "max_w": 50},
                     {"t": "rect", "x": 58, "y": 19.5, "w": 24, "h": 5.2, "fill": "$accent", "r": 2.6,
                      "if": "open_to_work"},
                     {"t": "text", "value": "OPEN TO WORK", "x": 70, "y": 23.2, "size": 5.5, "font": "bold",
                      "align": "center", "color": "$on_accent", "if": "open_to_work"},
                     {"t": "text", "value": "TOP SKILLS", "x": 5, "y": 29, "size": 5.5, "font": "bold",
                      "color": "$accent_ink"},
                     {"t": "text", "bind": "skills", "x": 5, "y": 33, "size": 6.5, "color": "$text", "max_w": 76,
                      "wrap": [2, 3.6], "label": "Skills"},
                     {"t": "contacts", "x": 5, "y": 44.5, "step": 3.8, "max_w": 77, "size": 6, "limit": 2,
                      "color": "$text", "label_color": "$primary"}]},
                 "back": {"background": "$bg", "elements": [
                     {"t": "text", "value": "EDUCATION", "x": 5, "y": 9, "size": 5.5, "font": "bold",
                      "color": "$accent_ink"},
                     {"t": "text", "bind": "edu1", "x": 5, "y": 13.5, "size": 6, "color": "$text", "max_w": 46,
                      "label": "Education"},
                     {"t": "text", "bind": "edu2", "x": 5, "y": 17.5, "size": 6, "color": "$text", "max_w": 46,
                      "label": "Education"},
                     {"t": "text", "value": "LATEST ROLE", "x": 5, "y": 26, "size": 5.5, "font": "bold",
                      "color": "$accent_ink", "if": "latest_role"},
                     {"t": "text", "bind": "latest_role", "x": 5, "y": 30.5, "size": 6.5, "font": "bold",
                      "color": "$text", "max_w": 46, "label": "Role"},
                     {"t": "text", "bind": "latest_org", "x": 5, "y": 34.5, "size": 6, "color": "$text", "max_w": 46,
                      "label": "Organisation"},
                     {"t": "text", "bind": "url", "x": 5, "y": 44, "size": 5.5, "min": 4.5, "color": "$primary",
                      "max_w": 47, "label": "URL"},
                     {"t": "brand", "x": 5, "y": 49.5},
                     _qrbox(56, 9, 26),
                     {"t": "text", "value": "Scan for full resume", "x": 69, "y": 42, "size": 5.5,
                      "align": "center", "max_w": 28, "color": "$text"}]}}},
    "resume_compact": {
        "name": "Resume Compact", "type": "resume", "orientation": "landscape", "sort": 70,
        "description": "Sidebar with photo and experience, skills-first layout.",
        "spec": {"orientation": "landscape", "defaults": {"primary_color": "#0f766e"},
                 "front": {"background": "$bg", "elements": [
                     {"t": "rect", "x": 0, "y": 0, "w": 27, "h": H, "fill": "$primary"},
                     {"t": "image", "bind": "photo", "x": 5.5, "y": 6, "w": 16, "h": 16, "shape": "circle"},
                     {"t": "text", "fmt": "{experience_years}+", "x": 13.5, "y": 31, "size": 13, "font": "bold",
                      "align": "center", "color": "$on_primary", "if": "experience_years"},
                     {"t": "text", "value": "YEARS", "x": 13.5, "y": 35.5, "size": 5.5, "align": "center",
                      "color": "$on_primary", "if": "experience_years"},
                     {"t": "text", "bind": "display_name", "x": 31, "y": 12, "size": 11, "font": "bold",
                      "color": "$text", "max_w": 51, "label": "Name"},
                     {"t": "text", "bind": "title", "x": 31, "y": 17.5, "size": 7, "color": "$primary", "max_w": 51,
                      "label": "Title"},
                     {"t": "text", "value": "SKILLS", "x": 31, "y": 24, "size": 5.5, "font": "bold",
                      "color": "$accent_ink"},
                     {"t": "text", "bind": "skills", "x": 31, "y": 28, "size": 6.2, "color": "$text", "max_w": 51,
                      "wrap": [3, 3.4], "label": "Skills"},
                     {"t": "contacts", "x": 31, "y": 43, "step": 3.7, "max_w": 51, "size": 5.8, "limit": 2,
                      "color": "$text", "label_color": "$primary"}]},
                 "back": {"background": "$primary", "elements": [
                     _qrbox(28.8, 6, 28),
                     {"t": "text", "value": "Scan for my full resume", "x": W / 2, "y": 41.5, "size": 7,
                      "font": "bold", "align": "center", "color": "$on_primary"},
                     {"t": "text", "bind": "url", "x": W / 2, "y": 46, "size": 5.5, "min": 4.5, "align": "center",
                      "max_w": 76, "color": "$on_primary", "label": "URL"},
                     {"t": "brand", "x": W / 2, "y": 50, "align": "center", "color": "$on_primary"}]}}},
    "resume_timeline": {
        "name": "Resume Timeline", "type": "resume", "orientation": "landscape", "sort": 80,
        "description": "Two-column experience and education summary with a ruled header.",
        "spec": {"orientation": "landscape", "defaults": {"font_family": "vera", "primary_color": "#1e3a8a"},
                 "front": {"background": "$bg", "elements": [
                     {"t": "text", "bind": "display_name", "x": 5, "y": 11, "size": 12, "font": "bold",
                      "color": "$text", "max_w": 76, "label": "Name"},
                     {"t": "text", "bind": "title", "x": 5, "y": 16.5, "size": 7, "color": "$primary", "max_w": 76,
                      "label": "Title"},
                     {"t": "rect", "x": 5, "y": 19, "w": 75.6, "h": 0.4, "fill": "$accent"},
                     {"t": "text", "value": "EXPERIENCE", "x": 5, "y": 24.5, "size": 5.5, "font": "bold",
                      "color": "$accent_ink"},
                     {"t": "text", "bind": "latest_role", "x": 5, "y": 29, "size": 6.5, "font": "bold",
                      "color": "$text", "max_w": 36, "label": "Role"},
                     {"t": "text", "bind": "latest_org", "x": 5, "y": 33, "size": 6, "color": "$text", "max_w": 36,
                      "label": "Organisation"},
                     {"t": "text", "value": "EDUCATION", "x": 45, "y": 24.5, "size": 5.5, "font": "bold",
                      "color": "$accent_ink"},
                     {"t": "text", "bind": "edu1", "x": 45, "y": 29, "size": 6, "color": "$text", "max_w": 36,
                      "label": "Education"},
                     {"t": "text", "bind": "edu2", "x": 45, "y": 33, "size": 6, "color": "$text", "max_w": 36,
                      "label": "Education"},
                     {"t": "text", "value": "SKILLS", "x": 5, "y": 40, "size": 5.5, "font": "bold",
                      "color": "$accent_ink"},
                     {"t": "text", "bind": "skills", "x": 5, "y": 44, "size": 6, "color": "$text", "max_w": 76,
                      "wrap": [2, 3.4], "label": "Skills"}]},
                 "back": {"background": "$primary", "elements": [
                     {"t": "text", "bind": "display_name", "x": 6, "y": 15, "size": 10, "font": "bold",
                      "color": "$on_primary", "max_w": 44, "label": "Name"},
                     {"t": "text", "bind": "years_label", "x": 6, "y": 20.5, "size": 6.5, "color": "$accent",
                      "max_w": 44},
                     {"t": "contacts", "x": 6, "y": 29, "step": 3.8, "max_w": 46, "size": 5.8, "limit": 3,
                      "color": "$on_primary", "label_color": "$accent"},
                     {"t": "brand", "x": 6, "y": 49.5, "color": "$on_primary"},
                     _qrbox(55.6, 11, 26),
                     {"t": "text", "value": "Scan for resume", "x": 68.6, "y": 44, "size": 5.5, "align": "center",
                      "color": "$on_primary"}]}}},
    "resume_portrait": {
        "name": "Resume Portrait", "type": "resume", "orientation": "portrait", "sort": 90,
        "description": "Portrait resume card: photo, skills and availability up front.",
        "spec": {"orientation": "portrait", "defaults": {"primary_color": "#7c3aed", "accent_color": "#f59e0b"},
                 "front": {"background": "$bg", "elements": [
                     {"t": "rect", "x": 0, "y": 0, "w": PW, "h": 25, "fill": "$primary"},
                     {"t": "image", "bind": "photo", "x": 18.99, "y": 5, "w": 16, "h": 16, "shape": "circle"},
                     {"t": "text", "bind": "display_name", "x": PW / 2, "y": 33, "size": 11, "font": "bold",
                      "align": "center", "max_w": 46, "color": "$text", "label": "Name"},
                     {"t": "text", "bind": "title", "x": PW / 2, "y": 38.5, "size": 7, "align": "center",
                      "max_w": 46, "color": "$primary", "label": "Title"},
                     {"t": "text", "value": "SKILLS", "x": 5, "y": 46, "size": 5.5, "font": "bold",
                      "color": "$accent_ink"},
                     {"t": "text", "bind": "skills", "x": 5, "y": 50, "size": 6, "color": "$text", "max_w": 44,
                      "wrap": [3, 3.4], "label": "Skills"},
                     {"t": "text", "bind": "years_label", "x": PW / 2, "y": 63, "size": 6.5, "font": "bold",
                      "align": "center", "max_w": 46, "color": "$text"},
                     {"t": "rect", "x": 13, "y": 65.5, "w": 28, "h": 5, "fill": "$accent", "r": 2.5,
                      "if": "open_to_work"},
                     {"t": "text", "value": "OPEN TO WORK", "x": PW / 2, "y": 69.1, "size": 5.5, "font": "bold",
                      "align": "center", "color": "$on_accent", "if": "open_to_work"},
                     {"t": "contacts", "x": 5, "y": 76.5, "step": 3.8, "max_w": 44, "size": 5.6, "limit": 2,
                      "color": "$text", "label_color": "$primary"}]},
                 "back": {"background": "$bg", "elements": [
                     _qrbox(11.99, 9, 30),
                     {"t": "text", "value": "Scan for full resume", "x": PW / 2, "y": 46, "size": 6.5,
                      "font": "bold", "align": "center", "color": "$text"},
                     {"t": "text", "bind": "url", "x": PW / 2, "y": 51.5, "size": 5, "min": 4.5, "align": "center",
                      "max_w": 46, "color": "$primary", "label": "URL"},
                     {"t": "text", "value": "EDUCATION", "x": 5, "y": 60, "size": 5.5, "font": "bold",
                      "color": "$accent_ink", "if": "edu1"},
                     {"t": "text", "bind": "edu1", "x": 5, "y": 64.5, "size": 5.8, "color": "$text", "max_w": 44,
                      "label": "Education"},
                     {"t": "text", "bind": "edu2", "x": 5, "y": 68.5, "size": 5.8, "color": "$text", "max_w": 44,
                      "label": "Education"},
                     {"t": "brand", "x": PW / 2, "y": 81, "align": "center"}]}}},
    "resume_bold": {
        "name": "Resume Bold", "type": "resume", "orientation": "landscape", "sort": 100,
        "description": "Dark statement front with latest role and education on the back.",
        "spec": {"orientation": "landscape", "defaults": {"primary_color": "#111827", "accent_color": "#c6a15b"},
                 "front": {"background": "$primary", "elements": [
                     {"t": "text", "bind": "display_name", "x": 6, "y": 16, "size": 15, "font": "bold",
                      "color": "$on_primary", "max_w": 74, "label": "Name"},
                     {"t": "text", "bind": "title", "x": 6, "y": 23, "size": 8, "color": "$accent", "max_w": 74,
                      "label": "Title"},
                     {"t": "text", "bind": "years_label", "x": 6, "y": 30, "size": 6.5, "font": "bold",
                      "color": "$on_primary", "max_w": 74},
                     {"t": "text", "bind": "skills", "x": 6, "y": 36, "size": 6.2, "color": "$on_primary",
                      "max_w": 74, "wrap": [2, 3.5], "label": "Skills"},
                     {"t": "contacts", "x": 6, "y": 47, "step": 3.6, "max_w": 74, "size": 5.8, "limit": 1,
                      "color": "$on_primary", "label_color": "$accent"}]},
                 "back": {"background": "$bg", "elements": [
                     _qrbox(6, 10, 26),
                     {"t": "text", "value": "Scan for resume", "x": 19, "y": 42, "size": 5.5, "align": "center",
                      "max_w": 26, "color": "$text"},
                     {"t": "text", "value": "LATEST ROLE", "x": 38, "y": 14, "size": 5.5, "font": "bold",
                      "color": "$accent_ink", "if": "latest_role"},
                     {"t": "text", "bind": "latest_role", "x": 38, "y": 18.5, "size": 6.5, "font": "bold",
                      "color": "$text", "max_w": 44, "label": "Role"},
                     {"t": "text", "bind": "latest_org", "x": 38, "y": 22.5, "size": 6, "color": "$text", "max_w": 44,
                      "label": "Organisation"},
                     {"t": "text", "value": "EDUCATION", "x": 38, "y": 29.5, "size": 5.5, "font": "bold",
                      "color": "$accent_ink", "if": "edu1"},
                     {"t": "text", "bind": "edu1", "x": 38, "y": 34, "size": 6, "color": "$text", "max_w": 44,
                      "label": "Education"},
                     {"t": "text", "bind": "url", "x": 38, "y": 44, "size": 5.5, "min": 4.5, "color": "$primary",
                      "max_w": 44, "label": "URL"},
                     BRAND_L]}}},
}


# ------------------------------------------------------------------ Sofzenix Signature (client reference design)
# Matte black, gold typography, centred identity on the front; a large QR and "Powered by Sofzenix" at the
# bottom-left of the back. Digital gold is a visual stand-in: metallic ink or foil depends on the print vendor.
# Measured from the client's reference photographs (references/pvc-card-front.jpg, pvc-card-back.jpg), in mm:
# front: name cap height ~5.2 / width ~40 / baseline ~24.0 (condensed bold); designation cap ~2.0, baseline ~28.7;
# company cap ~2.4 (larger than the designation), baseline ~32.5; block centred ~1.3 mm above the card middle.
# back: QR symbol ~29.2 mm square centred, no visible panel (gold modules on black); "powered by" baseline ~46.3 and
# the wordmark baseline ~50.1, 3.2 mm from the left edge.
SIG_GOLD = "#c9a961"
SIG_DEFAULTS = {"background_color": "#0b0b0c", "primary_color": "#0b0b0c", "accent_color": SIG_GOLD,
                "text_color": SIG_GOLD, "font_family": "inter", "name_font": "fjalla", "qr_style": "gold_on_black",
                "show_logo": False, "show_photo": False}
SIG_AX = {"left": 8.0, "center": W / 2, "right": W - 8.0}
SIG_QR_SYMBOL = 29.2


def _signature(kind: str, sort: int, name: str, description: str) -> dict:
    return {
        "name": name, "type": kind, "orientation": "landscape", "sort": sort, "premium": True,
        "description": description,
        "spec": {"orientation": "landscape", "defaults": SIG_DEFAULTS, "supports_align": True,
                 "front": {"background": "$bg", "elements": [
                     {"t": "stack", "cy": 25.7, "x": W / 2, "align": "center", "ax": SIG_AX, "max_w": 72,
                      "metrics": "cap", "items": [
                          {"image": "logo", "w": 22, "h": 8},
                          {"bind": "display_name", "size": 17.5, "font": "bold", "family": "name", "color": "$text",
                           "gap": 2.8, "label": "Name", "min": 9},
                          {"bind": "title", "size": 7.7, "font": "bold", "color": "$text", "gap": 2.7,
                           "label": "Designation"},
                          {"bind": "company", "size": 9.3, "font": "bold", "color": "$text", "gap": 1.4,
                           "label": "Company"},
                      ]}]},
                 "back": {"background": "$bg", "elements": [
                     {"t": "qr", "cx": W / 2, "cy": H / 2, "symbol": SIG_QR_SYMBOL, "max": H - 8.0},
                     {"t": "brand", "stacked": True, "x": 3.4, "y": 50.1, "color": "$text", "size": 6.1,
                      "mark_size": 9.9, "line_gap": 3.8, "family": "poppins", "lead_style": "bold"}]}}}


SPECS["signature"] = _signature(
    "visiting", 5, "Sofzenix Signature Black & Gold",
    "Premium matte black with gold typography: name, designation and company centred on the front; a large "
    "scannable QR on the back. Gold is shown digitally; metallic or foil gold depends on the print vendor.")
SPECS["signature_resume"] = _signature(
    "resume", 55, "Sofzenix Signature Resume",
    "The Signature black and gold card for employees and job seekers: name, title and company on the front; the "
    "QR on the back opens the published digital resume.")


# ------------------------------------------------------------------ client-required design (confirmed 2026-12-10)
# Flat artwork of the client's physical card (references/pvc-card-front.jpg, pvc-card-back.jpg), including its
# "powered by ZOZO" lockup (authorised use confirmed by the client, 2026-12-10): identical geometry
# to the Signature template, no logo, gold modules straight on black, and LOCKED: user and company style settings are
# ignored, so only the cardholder data (name, designation, company) and the unique QR change from card to card.
ORIGINAL_DEFAULTS = {**SIG_DEFAULTS, "qr_style": "gold_on_black", "show_logo": False, "show_photo": False,
                     "text_align": "", "text_scale": 1.0}


def _original(kind: str, sort: int) -> dict:
    sig = _signature(kind, sort, "", "")["spec"]
    front = {"background": "$bg", "elements": [{**sig["front"]["elements"][0], "items": [
        it for it in sig["front"]["elements"][0]["items"] if "image" not in it]}]}
    return {
        "name": "Original ZOZO Black & Gold PVC Card", "type": kind, "orientation": "landscape", "sort": sort,
        "premium": False,
        "description": "The client-approved physical card: matte black, centred gold name, designation and company; a "
                       "centred gold QR on the back. The layout is locked; only the cardholder details and QR change."
                       + (" The QR opens the published digital resume." if kind == "resume" else ""),
        "spec": {"orientation": "landscape", "defaults": ORIGINAL_DEFAULTS, "locked": True, "default": True,
                 "front": front, "back": {"background": "$bg", "elements": [
                     sig["back"]["elements"][0],  # the same centred gold-on-black QR
                     {**sig["back"]["elements"][1], "mark": "zozo", "x": 3.2}]}}}


SPECS["original"] = _original("visiting", 1)
SPECS["original_resume"] = _original("resume", 51)


SAMPLE_DATA = {
    "visiting": {"display_name": "Aarav Sharma", "title": "Head of Partnerships", "company": "Sofzenix Labs",
                 "email": "aarav@example.com", "phone": "+91 98765 43210", "whatsapp": "+91 98765 43210",
                 "website": "https://example.com", "location": "Bengaluru, India", "url": "example.com/q/sample"},
    "resume": {"display_name": "Priya Nair", "title": "Senior Data Engineer", "company": "Acme Analytics",
               "email": "priya@example.com", "phone": "+91 91234 56789", "website": "https://priya.dev",
               "location": "Hyderabad", "skills": "Python  \u00b7  Spark  \u00b7  SQL  \u00b7  Airflow",
               "experience_years": 7, "years_label": "7+ years experience", "open_to_work": True,
               "edu1": "B.Tech CSE, NIT Warangal (2017)", "edu2": "M.S. Data Science, IIIT-H (2019)",
               "latest_role": "Senior Data Engineer", "latest_org": "Acme Analytics", "url": "example.com/q/sample"},
}


# ------------------------------------------------------------------ client visiting card (final scope, 2026-12-11)
# The physical card the administrator downloads/prints for each client: the approved Black & Gold geometry (front:
# centred gold name, designation, company; back: centred gold QR straight on black and the client-requested
# "powered by / Sofzenix" lockup bottom-left where the reference has its ZOZO lockup) WITHOUT any third-party mark,
# no logo, no photograph. Not a selectable template (not in SPECS): served by GET /admin/identities/{id}/visiting-card.
# Long names/companies shrink (to the `min` sizes) inside a 77 mm text width before anything is shortened; a
# shortened line is reported as a layout warning.
# Back-side branding requested by the client (2026-12-11): the reference card's bottom-left two-line lockup with ZOZO
# replaced by Sofzenix -- small bold "powered by" (baseline ~46.3 mm) above the larger bold "Sofzenix" wordmark
# (baseline 50.1 mm), ink starting 3.2 mm from the left edge, as measured for the ZOZO lockup. It ends ~6 mm left of the
# QR's quiet zone. Same element as the Signature template's stacked brand.
def _client_card_branding() -> dict:
    return {**_signature("visiting", 0, "", "")["spec"]["back"]["elements"][1], "x": 3.2}


def _client_card() -> dict:
    orig = _original("visiting", 1)["spec"]
    mins = {"display_name": 7.0, "title": 5.0, "company": 5.0}
    stack = {**orig["front"]["elements"][0], "max_w": 77.0}
    stack["items"] = [{**it, "min": mins[it["bind"]]} for it in stack["items"]]
    return {"orientation": "landscape", "defaults": ORIGINAL_DEFAULTS, "locked": True,
            "front": {"background": "$bg", "elements": [stack]},
            "back": {"background": "$bg", "elements": [orig["back"]["elements"][0], _client_card_branding()]}}


CLIENT_CARD_SPEC = _client_card()
