EDUMIND AI - FIX NEXT.JS PROXY TIMEOUT (24-10-2026)

Log
  frontend: Failed to proxy http://backend:8000/.../generate [socket hang up, ECONNRESET]
  backend: POST /learning/documents/{document_id}/generate status 200 after 30338 ms

Cause suspected and strongly corroborated: Next.js default proxy rewrite timeout ~30 seconds.

Change
  frontend/next.config.ts adds experimental.proxyTimeout = 180000 milliseconds (3min).
  Kept all existing rewrites and BACKEND_INTERNAL_URL logic.

Steps on Windows CMD, from E:\java1\EduMind_AI-main:
  1. Backup frontend\next.config.ts
  2. Copy the file in this ZIP to frontend\next.config.ts
  3. docker compose --env-file .env.docker -f infra\docker\compose.full.yml config -q
  4. docker compose --env-file .env.docker -f infra\docker\compose.full.yml build frontend
  5. docker compose --env-file .env.docker -f infra\docker\compose.full.yml up -d --no-build --no-deps --force-recreate frontend

This fix only addresses the proxy connection cut off on slow AI requests.
It does not repair the separate 409 from ai_core when all knowledge units are needs_review:
  knowledge_extraction_no_valid_units statuses={needs_review: 6}, issue_codes=[uncertain_knowledge_claim]
Do not bypass Quality Gate and do not create duplicate questions.

On cloud hosting additional platform time limits might apply.
