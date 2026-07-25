FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/app/data \
    STORAGE_DIR=/app/storage \
    REPORTS_DIR=/app/reports \
    EMBEDDING_BACKEND=hash

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN python -m pip install --upgrade pip \
    && python -m pip install -r requirements.txt

COPY api ./api
COPY config ./config
COPY eval ./eval
COPY scripts ./scripts
COPY src ./src
COPY webui ./webui
COPY pyproject.toml README.md LICENSE ./

RUN mkdir -p /app/data /app/storage /app/reports /app/standards \
    && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"

CMD ["streamlit", "run", "webui/app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
