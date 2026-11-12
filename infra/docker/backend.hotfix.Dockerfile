
# Reuse the existing Backend image with AI dependencies installed.
ARG BACKEND_IMAGE=edumind-backend:base
FROM ${BACKEND_IMAGE}

USER root

# Refresh application source without reinstalling PyTorch.
COPY ai_core/ /app/ai_core/
COPY backend/ /app/backend/
COPY database/ /app/database/

# Prefer the refreshed source over previously installed packages.
ENV PYTHONPATH=/app/ai_core:/app/backend

WORKDIR /app/backend

# Refresh backend dependencies from the canonical manifest, keeping installed AI wheels.
RUN python -m pip install --no-cache-dir /app/backend \
 && python -c "import redis; import app.workers.pdf; import app.workers.v2"

USER edumind
