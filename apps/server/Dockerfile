# Imagem única do backend: API (FastAPI/Uvicorn) e workers Celery (io, cpu, ai).
# O Terraform (infra/apps/modules/server) escolhe o processo pelo `command`.

FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    POETRY_VIRTUALENVS_IN_PROJECT=true \
    POETRY_NO_INTERACTION=1

RUN pip install "poetry==2.5.2"

WORKDIR /app

# Dependências primeiro, para aproveitar o cache de camadas.
COPY pyproject.toml poetry.lock README.md ./
RUN poetry install --only main --no-root

COPY src ./src
RUN poetry install --only main


FROM python:3.12-slim AS runtime

# ffprobe/ffmpeg: mídia; LibreOffice: conversão de documentos para DOCX/PDF (BE-18).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg libreoffice-writer fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --system docflow && useradd --system --gid docflow --home /app docflow

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY --from=builder /app/.venv ./.venv
COPY --from=builder /app/src ./src
COPY alembic.ini ./
COPY alembic ./alembic

USER docflow

EXPOSE 8000

# Padrão: API. Antes de subir, aplica as migrações pendentes (idempotente).
CMD ["sh", "-c", "alembic upgrade head && uvicorn docflow.main:app --host 0.0.0.0 --port 8000"]
