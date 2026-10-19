# Next.js browser calls same-origin /api/v1. Next server rewrites to backend.
FROM node:22-bookworm-slim AS build
WORKDIR /work/frontend
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package*.json ./
# Prefer reproducible npm ci when a package-lock.json is supplied.
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; \
    else npm install --no-audit --no-fund; fi
COPY frontend/ ./

# NEXT_PUBLIC_* is inlined by Next.js DURING BUILD, not at container runtime.
ARG NEXT_PUBLIC_API_BASE_URL=/api/v1
ARG BACKEND_INTERNAL_URL=http://backend:8000
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL} \
    BACKEND_INTERNAL_URL=${BACKEND_INTERNAL_URL}
RUN npm run build

FROM node:22-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    BACKEND_INTERNAL_URL=http://backend:8000
COPY --from=build --chown=node:node /work/frontend/node_modules ./node_modules
COPY --from=build --chown=node:node /work/frontend/.next ./.next
COPY --from=build --chown=node:node /work/frontend/package.json ./package.json
COPY --from=build --chown=node:node /work/frontend/next.config.ts ./next.config.ts
COPY --from=build --chown=node:node /work/frontend/tsconfig.json ./tsconfig.json
# The app currently does not depend on a public/ folder.
USER node
EXPOSE 3000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
  CMD node -e "fetch('http://127.0.0.1:3000/').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["./node_modules/.bin/next", "start", "--hostname", "0.0.0.0", "--port", "3000"]
