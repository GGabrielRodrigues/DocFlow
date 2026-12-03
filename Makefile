# =============================================================================
# DocFlow Monorepo — Makefile de Desenvolvimento Local e Qualidade
# =============================================================================

COMPOSE_DEV := docker compose -f docker-compose.dev.yml --env-file .env

.PHONY: help setup env up down restart ps logs clean \
	web-install web-dev web-build web-lint web-test web-e2e web-check \
	server-install api-migrate api-dev worker-dev beat-dev \
	server-worker-io server-worker-cpu server-worker-ai server-lint server-test server-check \
	lint test infra-check

help:
	@echo "Comandos disponíveis no monorepo DocFlow:"
	@echo ""
	@echo "  Setup em um comando:"
	@echo "  make setup            Prepara .env, sobe serviços Docker, instala dependências (web + server) e aplica migrações"
	@echo ""
	@echo "  Serviços locais (Docker Compose):"
	@echo "  make env              Cria .env raiz e apps/web/.env a partir dos templates .env.example (se não existirem)"
	@echo "  make up               Sobe os serviços locais de apoio (Postgres, Redis, Silo e Mailpit)"
	@echo "  make down             Para e remove os containers de desenvolvimento local"
	@echo "  make restart          Reinicia os serviços de desenvolvimento local"
	@echo "  make ps               Lista o status dos containers de desenvolvimento local"
	@echo "  make logs             Acompanha os logs dos containers de desenvolvimento local"
	@echo "  make clean            Para os containers locais e apaga os volumes de dados (-v)"
	@echo ""
	@echo "  Aplicações locais:"
	@echo "  make web-install      Instala dependências do frontend (apps/web)"
	@echo "  make web-dev          Inicia o servidor de desenvolvimento do frontend (http://localhost:8443)"
	@echo "  make web-build        Executa o build de produção do frontend (apps/web)"
	@echo "  make server-install   Instala dependências do backend via Poetry (apps/server)"
	@echo "  make api-migrate      Aplica as migrações do banco local (Alembic) usando o .env da raiz"
	@echo "  make api-dev          Aplica migrações e inicia a API em http://localhost:8000 usando o .env da raiz"
	@echo "  make worker-dev       Inicia um worker Celery (filas io, cpu e ai) usando o .env da raiz"
	@echo "  make beat-dev         Inicia o agendador Celery Beat (retenção e limpeza) usando o .env da raiz"
	@echo ""
	@echo "  Qualidade, testes e infraestrutura:"
	@echo "  make lint             Executa format/lint/typecheck/segurança/contratos no frontend e no backend"
	@echo "  make test             Executa testes e build do frontend + testes com cobertura do backend"
	@echo "  make web-e2e          Executa a suíte end-to-end (Playwright) do frontend"
	@echo "  make web-check        Executa a esteira completa de qualidade do frontend"
	@echo "  make server-check     Executa a esteira completa de qualidade do backend"
	@echo "  make infra-check      Executa a esteira DevSecOps da infraestrutura (infra/Makefile)"

setup:
	@bash scripts/setup-local.sh

env:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "Arquivo .env criado a partir de .env.example."; \
	else \
		echo "Arquivo .env já existe."; \
	fi
	@if [ ! -f apps/web/.env ] && [ -f apps/web/.env.example ]; then \
		cp apps/web/.env.example apps/web/.env; \
		echo "Arquivo apps/web/.env criado a partir de apps/web/.env.example."; \
	else \
		echo "Arquivo apps/web/.env já existe."; \
	fi

up: env
	$(COMPOSE_DEV) up -d
	@echo ""
	@echo "Ambiente local iniciado com sucesso!"
	@echo "  - PostgreSQL : localhost:5432"
	@echo "  - Redis      : localhost:6379"
	@echo "  - Silo S3 API: http://localhost:9000"
	@echo "  - Silo UI    : http://localhost:9001"
	@echo "  - Mailpit UI : http://localhost:8025 (SMTP: localhost:1025)"

down:
	$(COMPOSE_DEV) down

restart: down up

ps:
	$(COMPOSE_DEV) ps

logs:
	$(COMPOSE_DEV) logs -f

clean:
	$(COMPOSE_DEV) down -v

web-install:
	@if command -v pnpm >/dev/null 2>&1; then \
		pnpm --dir apps/web install; \
	else \
		npm --prefix apps/web install; \
	fi

web-dev:
	npm --prefix apps/web run dev

web-build:
	npm --prefix apps/web run build

web-lint:
	npm --prefix apps/web run generate:api:check
	npm --prefix apps/web run format:check
	npm --prefix apps/web run lint
	npm --prefix apps/web run typecheck

web-test:
	npm --prefix apps/web run test

web-e2e:
	npm --prefix apps/web run test:e2e

web-check: web-lint web-test web-build

# Os alvos do backend exportam o .env da raiz para o processo (DATABASE_URL, REDIS_URL,
# S3_*, CORS_ALLOWED_ORIGINS, WEB_BASE_URL...), os mesmos nomes usados pelo docker-compose.dev.yml.
RUN_WITH_ENV := set -a && . ../../.env && set +a &&

server-install:
	poetry --directory apps/server install --no-interaction

api-migrate: env
	cd apps/server && $(RUN_WITH_ENV) poetry run alembic upgrade head

api-dev: api-migrate
	cd apps/server && $(RUN_WITH_ENV) DOCFLOW_DEBUG=true poetry run docflow-api

worker-dev: env
	cd apps/server && $(RUN_WITH_ENV) poetry run celery -A docflow.worker worker -Q io,cpu,ai --loglevel=info

beat-dev: env
	cd apps/server && $(RUN_WITH_ENV) poetry run celery -A docflow.worker beat --loglevel=info

server-worker-io: env
	cd apps/server && $(RUN_WITH_ENV) poetry run celery -A docflow.worker worker -Q io --loglevel=info

server-worker-cpu: env
	cd apps/server && $(RUN_WITH_ENV) poetry run celery -A docflow.worker worker -Q cpu --loglevel=info

server-worker-ai: env
	cd apps/server && $(RUN_WITH_ENV) poetry run celery -A docflow.worker worker -Q ai --loglevel=info

server-lint:
	poetry --directory apps/server run pip-audit --skip-editable
	poetry --directory apps/server run bandit -q -r src -ll
	poetry --directory apps/server run ruff check src tests
	poetry --directory apps/server run mypy src
	poetry --directory apps/server run lint-imports
	poetry --directory apps/server run docflow-openapi --check

server-test:
	poetry --directory apps/server run pytest --cov=docflow --cov-report=term-missing

server-check: server-lint server-test

lint: web-lint server-lint

test: web-test web-build server-test

infra-check:
	$(MAKE) -C infra check
