FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    KB_PDF_PATH=/app/KNOWLDEGE_BASE_ALUMNX.pdf \
    CHROMA_PERSIST_DIR=/app/backend/chroma_data

WORKDIR /app/backend

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY KNOWLDEGE_BASE_ALUMNX.pdf /app/KNOWLDEGE_BASE_ALUMNX.pdf
COPY backend/ ./

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
