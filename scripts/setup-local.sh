#!/usr/bin/env bash
# =============================================================================
# DocFlow — Setup Local em Um Comando (Linux / macOS / WSL / Git Bash)
# Uso: ./scripts/setup-local.sh [--skip-docker] [--skip-web] [--skip-server]
# =============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

SKIP_DOCKER=false
SKIP_WEB=false
SKIP_SERVER=false

for arg in "$@"; do
  case "$arg" in
    --skip-docker) SKIP_DOCKER=true ;;
    --skip-web) SKIP_WEB=true ;;
    --skip-server) SKIP_SERVER=true ;;
    -h|--help)
      echo "Uso: ./scripts/setup-local.sh [--skip-docker] [--skip-web] [--skip-server]"
      exit 0
      ;;
    *)
      echo "Opção desconhecida: $arg" >&2
      echo "Uso: ./scripts/setup-local.sh [--skip-docker] [--skip-web] [--skip-server]" >&2
      exit 1
      ;;
  esac
done

log() {
  printf "\n==> %s\n" "$1"
}

warn() {
  printf "[AVISO] %s\n" "$1" >&2
}

require_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "[ERRO] Ferramenta obrigatória não encontrada no PATH: $1 ($2)" >&2
    exit 1
  fi
}

log "[1/5] Verificando pré-requisitos"
if [ "$SKIP_DOCKER" = false ]; then
  require_cmd docker "instale o Docker Desktop ou Docker Engine + Compose v2"
  docker compose version >/dev/null 2>&1 || {
    echo "[ERRO] Docker Compose v2 ('docker compose') não está disponível." >&2
    exit 1
  }
fi

if [ "$SKIP_WEB" = false ]; then
  require_cmd node "instale Node.js >= 20 (recomendado 22 LTS)"
  if ! command -v pnpm >/dev/null 2>&1 && ! command -v npm >/dev/null 2>&1; then
    echo "[ERRO] Instale pnpm ou npm para gerenciar dependências de apps/web." >&2
    exit 1
  fi
fi

if [ "$SKIP_SERVER" = false ]; then
  require_cmd poetry "instale Poetry (pipx install poetry) com Python 3.12+"
  if ! command -v ffprobe >/dev/null 2>&1 || ! command -v ffmpeg >/dev/null 2>&1; then
    warn "ffmpeg/ffprobe não encontrado no PATH. Validação de mídia (fila io), transcrição (fila ai) e compressão (fila cpu) exigem FFmpeg."
  fi
  if ! command -v soffice >/dev/null 2>&1 && ! command -v libreoffice >/dev/null 2>&1; then
    warn "LibreOffice (soffice) não encontrado no PATH. Exportação de documentos em PDF na fila cpu exige LibreOffice."
  fi
fi

log "[2/5] Configurando arquivos .env locais"
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Criado .env a partir de .env.example."
else
  echo "Mantido .env existente."
fi

if [ ! -f apps/web/.env ] && [ -f apps/web/.env.example ]; then
  cp apps/web/.env.example apps/web/.env
  echo "Criado apps/web/.env a partir de apps/web/.env.example."
else
  echo "Mantido apps/web/.env existente."
fi

if [ "$SKIP_DOCKER" = false ]; then
  log "[3/5] Subindo serviços de apoio (PostgreSQL, Redis, Silo S3 e Mailpit)"
  docker compose -f docker-compose.dev.yml --env-file .env up -d
  echo "Aguardando healthchecks de PostgreSQL, Redis e Silo..."
  for svc in docflow-dev-postgres docflow-dev-redis docflow-dev-silo; do
    healthy=false
    for _ in $(seq 1 30); do
      status="$(docker inspect --format='{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$svc" 2>/dev/null || echo "starting")"
      if [ "$status" = "healthy" ]; then
        echo "  [OK] $svc saudável."
        healthy=true
        break
      fi
      sleep 2
    done
    if [ "$healthy" = false ]; then
      warn "O contêiner $svc não reportou status 'healthy' dentro do tempo limite. Verifique com 'docker compose -f docker-compose.dev.yml logs $svc'."
    fi
  done
else
  log "[3/5] Serviços Docker ignorados (--skip-docker)"
fi

if [ "$SKIP_WEB" = false ]; then
  log "[4/5] Instalando dependências do frontend (apps/web)"
  if command -v pnpm >/dev/null 2>&1; then
    pnpm --dir apps/web install
  else
    npm --prefix apps/web install
  fi
else
  log "[4/5] Frontend ignorado (--skip-web)"
fi

if [ "$SKIP_SERVER" = false ]; then
  log "[5/5] Instalando dependências do backend (apps/server) e aplicando migrações Alembic"
  poetry --directory apps/server install --no-interaction
  if [ "$SKIP_DOCKER" = false ]; then
    (
      set -a
      # shellcheck disable=SC1091
      . "$ROOT_DIR/.env"
      set +a
      cd "$ROOT_DIR/apps/server"
      poetry run alembic upgrade head
    )
  else
    poetry --directory apps/server run alembic upgrade head
  fi
else
  log "[5/5] Backend ignorado (--skip-server)"
fi

printf "\n=============================================================================\n"
printf " Setup local do DocFlow concluído com sucesso!\n"
printf "=============================================================================\n"
printf " Serviços de apoio (docker-compose.dev.yml):\n"
printf "   - PostgreSQL : localhost:5432 (db: docflow_dev | user: docflow)\n"
printf "   - Redis      : localhost:6379\n"
printf "   - Silo S3 API: http://localhost:9000\n"
printf "   - Silo UI    : http://localhost:9001\n"
printf "   - Mailpit UI : http://localhost:8025 (SMTP: localhost:1025)\n"
printf "\n"
printf " Próximos passos (abra terminais separados):\n"
printf "   1) API      : make api-dev         (http://localhost:8000/docs)\n"
printf "   2) Frontend : make web-dev         (http://localhost:8443)\n"
printf "   3) Workers  : make worker-dev      (filas io, cpu e ai)\n"
printf "   4) Agendador: make beat-dev        (opcional: Celery Beat)\n"
printf "   5) Qualidade: make lint && make test\n"
printf "=============================================================================\n"
