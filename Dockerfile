# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface \
    PROMAN_HOST=0.0.0.0 \
    PROMAN_PORT=8000 \
    INFERENCE_BACKEND=onnx \
    ONNX_INTRA_OP_THREADS=6

WORKDIR /app

# Install lean runtime dependencies (CPU-only PyTorch + onnx/onnxruntime)
COPY requirements-docker.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements-docker.txt \
    && python -m spacy download xx_ent_wiki_sm

# Copy core backend source files and ONNX export helper (no datasets/tests/secrets)
COPY main.py person_postprocessing.py prompt_segmentation.py ./
COPY eval/ner_diagnosis/export_onnx.py ./eval/ner_diagnosis/export_onnx.py

# Create cache & ONNX artifact directories owned by non-root user
RUN useradd --create-home --shell /usr/sbin/nologin proman \
    && mkdir -p /app/.cache/huggingface /app/eval/ner_diagnosis/artifacts/onnx_models \
    && chown -R proman:proman /app

USER proman

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

CMD ["python", "main.py"]
