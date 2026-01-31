# ==============================================
# Knowledge Base Service - Dockerfile
# ==============================================

FROM python:3.11-slim as builder

WORKDIR /build

RUN apt-get update && \
    apt-get install -y --no-install-recommends build-essential && \
    rm -rf /var/lib/apt/lists/*

COPY services/knowledge-base/requirements.txt .

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends curl && \
    rm -rf /var/lib/apt/lists/*

COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONPATH=/app

# HuggingFace configuration - use /app/.cache for model storage
ENV HF_HOME=/app/.cache/huggingface
ENV TRANSFORMERS_CACHE=/app/.cache/huggingface
ENV HUGGINGFACE_HUB_CACHE=/app/.cache/huggingface
ENV HF_HUB_CACHE=/app/.cache/huggingface
ENV HF_DATASETS_CACHE=/app/.cache/huggingface/datasets
ENV HF_HUB_DISABLE_TELEMETRY=1
ENV HF_HUB_DISABLE_SYMLINKS_WARNING=1
ENV HF_HUB_OFFLINE=0
ENV TOKENIZERS_PARALLELISM=false
# Disable token lookup completely
ENV HF_TOKEN=""
ENV HUGGING_FACE_HUB_TOKEN=""
ENV HF_HUB_DISABLE_IMPLICIT_TOKEN=1

COPY shared/ /app/shared/
COPY services/knowledge-base/ /app/services/knowledge-base/

WORKDIR /app/services/knowledge-base

# Create user and cache directory with proper permissions
RUN useradd -m -u 1000 appuser && \
    mkdir -p /app/.cache/huggingface && \
    chown -R appuser:appuser /app

USER appuser

EXPOSE 8004 9090

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8004/health || exit 1

CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8004"]
