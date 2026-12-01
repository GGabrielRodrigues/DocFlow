FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_NO_INTERACTION=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    PYTHONPATH=/app/src

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml poetry.lock ./
RUN pip install --no-cache-dir "poetry==2.5.2" \
    && poetry install --only main --no-root --no-ansi

COPY . .
RUN poetry install --only main --no-ansi \
    && groupadd --system docflow \
    && useradd --system --gid docflow --home-dir /app docflow \
    && chown -R docflow:docflow /app

USER docflow

EXPOSE 8000

CMD ["uvicorn", "docflow.main:app", "--host", "0.0.0.0", "--port", "8000"]
