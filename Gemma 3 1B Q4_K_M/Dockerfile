FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential cmake curl git \
    && rm -rf /var/lib/apt/lists/*

COPY api/requirements.txt .
RUN CMAKE_ARGS="-DLLAMA_BLAS=OFF" pip install --no-cache-dir -r requirements.txt

COPY api/server.py .
COPY ui/ ./ui/

# Model is baked into the image at build time
# Place gemma.gguf in ./model/ before building
COPY model/gemma.gguf /app/model/gemma.gguf

ENV MODEL_PATH=/app/model/gemma.gguf \
    N_CTX=2048 \
    N_THREADS=4 \
    MAX_TOKENS=512 \
    ENVIRONMENT=dev

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
