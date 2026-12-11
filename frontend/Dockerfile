# syntax=docker/dockerfile:1
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
# Rewrites (/api/v1 -> FastAPI) are resolved at build time, so the backend URL is a build argument.
ARG BACKEND_URL=http://backend:8000
ARG SITE_URL=
# Revised client scope: commercial pages and public sign-up stay off unless these are "true" (match the backend).
ARG NEXT_PUBLIC_COMMERCE_ENABLED=false
ARG NEXT_PUBLIC_PUBLIC_SIGNUP_ENABLED=false
ENV BACKEND_URL=$BACKEND_URL SITE_URL=$SITE_URL NEXT_TELEMETRY_DISABLED=1 \
    NEXT_PUBLIC_COMMERCE_ENABLED=$NEXT_PUBLIC_COMMERCE_ENABLED NEXT_PUBLIC_PUBLIC_SIGNUP_ENABLED=$NEXT_PUBLIC_PUBLIC_SIGNUP_ENABLED
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS run
WORKDIR /app
# Server components also call FastAPI directly at request time (e.g. public profile metadata), so the backend URL
# must exist at runtime too, not only for the build-time rewrites.
ARG BACKEND_URL=http://backend:8000
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0 BACKEND_URL=$BACKEND_URL
RUN addgroup -S app && adduser -S app -G app
COPY --from=build --chown=app:app /app/.next/standalone ./
COPY --from=build --chown=app:app /app/.next/static ./.next/static
COPY --from=build --chown=app:app /app/public ./public
USER app
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD wget -q -O /dev/null http://127.0.0.1:3000/ || exit 1
CMD ["node", "server.js"]
