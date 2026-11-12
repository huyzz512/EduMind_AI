# Compatibility wrapper only. Build the current source image first:
# docker compose --env-file .env.docker -f infra/docker/compose.full.yml build migrate
# redis is declared in backend/pyproject.toml and installed by backend.Dockerfile.
ARG BACKEND_IMAGE=edumind-backend:local
FROM ${BACKEND_IMAGE}

# Fail clearly on a stale base image rather than layering another dependency set.
RUN python -c "import redis"

USER edumind
