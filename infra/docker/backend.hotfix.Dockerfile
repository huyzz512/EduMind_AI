
# Reuse the existing Backend image with AI dependencies installed.
FROM edumind-backend:base

# Refresh application source without reinstalling PyTorch.
COPY ai_core/ /app/ai_core/
COPY backend/app/ /app/backend/app/
COPY database/ /app/database/

# Prefer the refreshed source over previously installed packages.
ENV PYTHONPATH=/app/ai_core:/app/backend

WORKDIR /app/backend
