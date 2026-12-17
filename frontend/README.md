# Sofzenix Smart Digital Identity Platform — website

Next.js (App Router, TypeScript, Tailwind CSS) website: the administrator console (`/admin`), public client profiles
(`/p/<name>`), the QR resolver (`/q/<token>`) and the homepage. The browser calls the API on the same origin
(`/api/v1/*`); Next.js forwards those requests to `BACKEND_URL`.

```bash
cp .env.example .env.local     # BACKEND_URL (default http://localhost:8000), SITE_URL
npm ci
npm run dev                    # development, http://localhost:3000
npm run build && npm start     # production build
npm run lint && npm run typecheck     # typecheck generates the route types first
npm run e2e                    # browser tests (see ../docs/TESTING.md)
```

Installation, deployment and use: see `../README.md` and `../docs/`.
