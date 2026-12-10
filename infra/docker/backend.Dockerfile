# EduMind AI Backend + ai_core; Docker build context MUST be repository root.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app/ai_core:/app/backend

WORKDIR /app
# Copy sources required by editable-independent package installation.
COPY ai_core/ /app/ai_core/
COPY backend/ /app/backend/
COPY database/ /app/database/

# Install AI Core first; parser uses PyMuPDF wheel and NumPy.
# Model weights and paid API credentials are NOT baked into the image.
RUN python -m pip install --upgrade pip \
 && python -m pip install /app/ai_core /app/backend \
 && python -c "import redis; import app.workers.pdf; import app.workers.v2" \
 && useradd --create-home --uid 10001 edumind \
 && mkdir -p /app/backend/uploads \
 && chown -R edumind:edumind /app/backend/uploads

# Real BGE-M3 requires the optional FlagEmbedding/Torch dependency stack.
ARG INSTALL_REAL_EMBEDDING=false
RUN if [ "$INSTALL_REAL_EMBEDDING" = "true" ]; then \
      python -m pip install '/app/ai_core[embedding]'; \
    fi

USER edumind
WORKDIR /app/backend
EXPOSE 8000

# Check database connectivity too. No writes, no external model call.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/v1/health/db', timeout=3).read()" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
