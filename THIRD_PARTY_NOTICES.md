# Third-party notices — Sofzenix Smart Digital Identity Platform

The platform is built on open-source software. Each component keeps its own licence; the licence texts are included in
the installed packages (Python: `site-packages/*.dist-info`, Node.js: `node_modules/*/LICENSE`) and, for the fonts, in
`backend/app/assets/fonts`. This list covers what the production images contain (checked on the release build).

## Backend (Python 3.12, `backend/requirements.txt` pinned by `backend/constraints.txt`)

| Package | Version | Licence |
|---|---|---|
| alembic | 1.20.1 | MIT |
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| argon2-cffi-bindings | 26.2.0 | MIT |
| boto3 | 1.44.23 | Apache-2.0 |
| botocore | 1.44.23 | Apache-2.0 |
| certifi | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| cffi | 2.1.1 | MIT-0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| cryptography | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| dnspython | 2.9.2 | ISC |
| email-validator | 2.4.0 | The Unlicense (Unlicense) |
| et_xmlfile | 2.0.0 | MIT License |
| fastapi | 0.167.0 | MIT |
| h11 | 0.16.0 | MIT License |
| httpcore | 1.0.9 | BSD-3-Clause |
| httptools | 0.9.0 | MIT |
| httpx | 0.29.0 | BSD-3-Clause |
| idna | 3.22 | BSD-3-Clause |
| jmespath | 1.1.0 | MIT License |
| Mako | 1.4.3 | MIT |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| openpyxl | 3.1.5 | MIT License |
| opentelemetry-api | 1.46.1 | Apache-2.0 |
| pillow | 13.0.0 | MIT-CMU |
| pycparser | 3.12 | BSD-3-Clause |
| pydantic | 2.14.4 | MIT |
| pydantic-settings | 2.16.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| PyJWT | 2.15.1 | MIT |
| PyMySQL | 1.2.4 | MIT |
| pypdf | 7.3.1 | BSD-3-Clause |
| pypdfium2 | 5.15.2 | BSD-3-Clause, Apache-2.0, dependency licenses |
| python-dateutil | 2.9.0.post0 | BSD License; Apache Software License |
| python-dotenv | 1.2.4 | BSD-3-Clause |
| python-multipart | 0.0.34 | Apache-2.0 |
| PyYAML | 6.0.4 | MIT License |
| reportlab | 5.1.3 | BSD License |
| s3transfer | 0.19.3 | Apache Software License |
| segno | 1.6.6 | BSD License |
| six | 1.17.0 | MIT License |
| SQLAlchemy | 2.1.10 | MIT |
| starlette | 1.10.0 | BSD-3-Clause |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| urllib3 | 2.8.0 | MIT |
| uvicorn | 0.56.0 | BSD-3-Clause |
| uvloop | 0.24.0 | Apache Software License; MIT License |
| watchfiles | 1.3.0 | MIT License |
| websockets | 17.4 | BSD-3-Clause |
| zxing-cpp | 3.2.2 | Apache-2.0 |

Base image: `python:3.12-slim` (Debian; Python Software Foundation License and the Debian packages' own licences).

## Frontend (Node.js 22, `frontend/package.json` pinned by `frontend/package-lock.json`)

Direct runtime dependencies:

| Package | Version | Licence |
|---|---|---|
| @base-ui/react | 1.9.0 | MIT |
| class-variance-authority | 0.7.1 | Apache-2.0 |
| cn | 0.5.2 | MIT |
| lucide-react | 1.89.0 | ISC |
| next | 16.5.1 | MIT |
| next-themes | 0.4.6 | MIT |
| react | 19.3.1 | MIT |
| react-dom | 19.3.1 | MIT |
| react-easy-crop | 6.2.5 | MIT |
| shadcn | 4.24.1 | MIT |
| sonner | 2.0.8 | MIT |
| tw-animate-css | 1.4.0 | MIT |

All 275 runtime packages (direct and indirect): 226 MIT, 17 ISC, 13 Apache-2.0, 7 BSD-3-Clause, 4 BSD-2-Clause,
4 BlueOak-1.0.0, 1 0BSD, 1 MIT OR CC0-1.0, 1 CC-BY-4.0 (`caniuse-lite`, browser support data) and the platform image
library `sharp`, whose prebuilt binary includes libvips under LGPL-3.0-or-later (dynamically linked; Apache-2.0 for sharp
itself). Base image: `node:22-alpine`.

## Fonts

| Font | Use | Licence |
|---|---|---|
| Manrope, Inter, Poppins | Website (served from the site through `next/font`) | SIL Open Font License 1.1 |
| Inter, Poppins, Crimson Text, Fjalla One | Printed card artwork (`backend/app/assets/fonts`) | SIL Open Font License 1.1 (`OFL-*.txt`) |
| Bitstream Vera | Printed card artwork | Bitstream Vera licence (`LICENSE-Bitstream-Vera.txt`) |

## Not included in production

- The retired visiting card OCR (`backend/requirements-ocr.txt`: RapidOCR, Apache-2.0; ONNX Runtime, MIT; PaddleOCR
  PP-OCRv5 models, Apache-2.0) is not installed in the production image.
- The MySQL server (GPL-2.0) runs separately and is not part of this software.
- Development and test tools (pytest, ruff, Playwright, ESLint, TypeScript) are not part of the production images.

Sofzenix branding (logo, company QR code and card artwork) belongs to Sofzenix IT Solutions.
