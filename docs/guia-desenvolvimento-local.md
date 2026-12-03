# Guia de Desenvolvimento Local — DocFlow (`docs/guia-desenvolvimento-local.md`)

Este guia descreve como preparar, executar, testar e depurar o ambiente de desenvolvimento local completo do monorepo **DocFlow** (frontend React/Vite, backend FastAPI, workers Celery + Celery Beat e serviços de apoio em Docker).

Ele atende à issue **`DOC-15`** em conjunto com o [Runbook de Operação em Produção](./runbook-operacao.md).

> [!TIP]
> **Quer começar agora em 1 comando?**
> - **Linux / macOS / WSL / Git Bash:** `make setup` (ou `./scripts/setup-local.sh`)
> - **Windows (PowerShell):** `.\scripts\setup-local.ps1`

---

## 1. Arquitetura do Ambiente Local

Em desenvolvimento, os serviços de estado rodam via [`docker-compose.dev.yml`](../docker-compose.dev.yml), enquanto o frontend (`apps/web`), a API (`apps/server`) e os workers Celery executam localmente com *hot reload* para agilidade no ciclo de desenvolvimento e TDD.

```mermaid
flowchart LR
  Dev["Desenvolvedor\n(Navegador)"]

  subgraph Host["Processos Locais (Hot Reload)"]
    Web["Frontend Vite\napps/web\nhttp://localhost:8443"]
    API["API FastAPI (Uvicorn)\napps/server\nhttp://localhost:8000"]
    Workers["Workers Celery + Beat\nfilas: io | cpu | ai"]
  end

  subgraph Compose["Docker Compose (docker-compose.dev.yml)"]
    PG[("PostgreSQL 16\nlocalhost:5432")]
    Redis[("Redis 7\nlocalhost:6379")]
    Silo[("Silo S3 (MinIO fork)\nAPI :9000 | UI :9001")]
    Mail["Mailpit\nSMTP :1025 | UI :8025"]
  end

  Dev --> Web
  Web -->|REST / OpenAPI| API
  Web -->|Upload multipart direto| Silo
  API --> PG
  API --> Redis
  API --> Silo
  API --> Mail
  Workers --> Redis
  Workers --> PG
  Workers --> Silo
  Workers --> Mail
```

---

## 2. Pré-requisitos

| Ferramenta | Versão recomendada | Obrigatória para | Verificação rápida |
| :--- | :--- | :--- | :--- |
| **Git** | `>= 2.40` | Todo o monorepo | `git --version` |
| **Docker + Docker Compose v2** | Docker `>= 24` / Compose `v2+` | Serviços de apoio (`postgres`, `redis`, `silo`, `mailpit`) e `make infra-check` | `docker compose version` |
| **Node.js** + **npm** (ou **pnpm**) | Node `22 LTS` (`>= 20`) | Frontend (`apps/web`), cliente OpenAPI e testes E2E Playwright | `node -v && npm -v` |
| **Python** + **Poetry** | Python `3.12+` / Poetry `>= 1.8` | Backend e workers (`apps/server`) | `python --version && poetry --version` |
| **FFmpeg (`ffmpeg` / `ffprobe`)** | Qualquer versão recente no `PATH` | Validação de mídia (`fila io`), extração de áudio (`fila ai`) e compressão (`fila cpu`) | `ffprobe -version` |
| **LibreOffice (`soffice`)** | Opcional para dev geral | Exportação assíncrona de documentos em PDF (`WK-10`, fila `cpu`) | `soffice --version` |
| **GNU Make** | Opcional no Windows | Atalhos do [`Makefile`](../Makefile) (no Windows, use `.\scripts\setup-local.ps1` ou Git Bash/WSL) | `make --version` |

---

## 3. Setup Local em Um Comando

### Linux, macOS, WSL ou Git Bash

```bash
make setup
```

*(Alternativa direta sem `make`: `./scripts/setup-local.sh`)*

### Windows (PowerShell nativo)

```powershell
.\scripts\setup-local.ps1
```

### O que o comando de setup automatiza

1. **Valida pré-requisitos** no `PATH` (`docker compose`, `node`, `npm`/`pnpm`, `poetry` e emite aviso se `ffmpeg`/`ffprobe` ou `soffice` estiverem ausentes).
2. **Cria os arquivos de ambiente** sem sobrescrever configurações existentes:
   - `.env` na raiz a partir de [`.env.example`](../.env.example);
   - `apps/web/.env` a partir de [`apps/web/.env.example`](../apps/web/.env.example).
3. **Sobe os serviços de apoio** via [`docker-compose.dev.yml`](../docker-compose.dev.yml) e aguarda os healthchecks de `postgres`, `redis` e `silo` (o contêiner `silo-setup` usa `mc` para criar os buckets `media-raw`, `media-processed`, `documents` com versionamento e o usuário de aplicação).
4. **Instala dependências** do frontend (`apps/web` via `pnpm` ou `npm`) e do backend (`apps/server` via `poetry install --no-interaction`).
5. **Executa as migrações Alembic** contra o PostgreSQL local (`alembic upgrade head` com o `.env` da raiz carregado).

### Opções úteis para setup parcial

Se quiser preparar apenas uma fatia do ambiente:

```bash
# Linux / macOS / Git Bash
./scripts/setup-local.sh --skip-docker
./scripts/setup-local.sh --skip-server
./scripts/setup-local.sh --skip-web
```

```powershell
# Windows PowerShell
.\scripts\setup-local.ps1 -SkipDocker
.\scripts\setup-local.ps1 -SkipServer
.\scripts\setup-local.ps1 -SkipWeb
```

---

## 4. Portas, URLs e Credenciais de Desenvolvimento

> [!IMPORTANT]
> As credenciais abaixo existem **exclusivamente** para o ambiente de desenvolvimento local em `.env.example` e `docker-compose.dev.yml`. **Nunca** reutilize senhas de desenvolvimento em produção.

| Serviço | Endpoint / Porta Local | Credenciais Padrão (Dev) | Finalidade |
| :--- | :--- | :--- | :--- |
| **Frontend (`apps/web`)** | `http://localhost:8443` | Demo Admin: `marina@demo.com` / `demo123`<br>Demo Func.: `rafael@horizonte.edu.br` / `demo123` | SPA React 19 + Vite (HMR). Altere a porta com `PORT=3000`. |
| **Backend API (`apps/server`)** | `http://localhost:8000`<br>Swagger: `/docs` (`DOCFLOW_DEBUG=true`)<br>Health: `/health`, `/ready` e `/metrics` | JWT local (`JWT_SECRET_KEY` em `.env`) | API HTTP FastAPI + Uvicorn + métricas Prometheus. |
| **PostgreSQL 16** | `localhost:5432` | DB: `docflow_dev`<br>User: `docflow`<br>Pass: `docflow_dev_secret` | Banco relacional principal com logs de conexão e *slow queries* (> 500 ms). |
| **Redis 7** | `localhost:6379` | Pass: `docflow_redis_dev_secret` | Broker/backend do Celery, sessões de refresh e *rate limiting*. |
| **Silo S3 (API)** | `http://localhost:9000` | Access Key: `docflow_app_dev`<br>Secret Key: `docflow_app_dev_secret` | Object Storage S3-compatível com buckets `media-raw`, `media-processed` e `documents` (versionado). |
| **Silo S3 (Console Web)** | `http://localhost:9001` | Root: `silo_admin` / `silo_admin_dev_secret` | Inspeção visual de buckets, objetos e políticas CORS. |
| **Mailpit (SMTP + Web UI)** | UI: `http://localhost:8025`<br>SMTP: `localhost:1025` | Sem autenticação | Captura todos os e-mails transacionais enviados localmente (convites, reset de senha, validações). |

---

## 5. Executando as Aplicações no Dia a Dia

Com o setup concluído, abra terminais separados conforme os módulos em que estiver trabalhando:

### 5.1. Backend API (`apps/server`)

Os alvos `make api-*` e `make worker-dev` exportam automaticamente o `.env` da raiz (`DATABASE_URL`, `REDIS_URL`, `S3_*`, `CORS_ALLOWED_ORIGINS`, `WEB_BASE_URL` etc.), os mesmos nomes usados pelo Terraform em produção:

```bash
# Aplica migrações pendentes e inicia a API em http://localhost:8000 (com /docs ativo)
make api-dev
```

```powershell
# Windows PowerShell (modo rápido sem Docker usa SQLite local; com .env carregado usa Postgres/Silo)
$env:DOCFLOW_DEBUG = "true"
poetry --directory apps/server run docflow-api
```

Endpoints rápidos de verificação:
- `GET http://localhost:8000/health` → retorna `{"status": "ok", "service": "docflow-api"}`.
- `GET http://localhost:8000/ready` → verifica prontidão das dependências configuradas.
- `GET http://localhost:8000/metrics` → métricas Golden Signals em formato Prometheus.
- `GET http://localhost:8000/docs` → documentação interativa OpenAPI (ativa quando `DOCFLOW_DEBUG=true`).

### 5.2. Workers Assíncronos e Agendador (Celery + Celery Beat)

Em desenvolvimento local, você pode subir um único worker consumindo as 3 filas (`io`, `cpu`, `ai`) ou processos isolados espelhando a produção:

```bash
# Modo unificado (prático para desenvolvimento local)
make worker-dev

# Ou filas isoladas (espelhando produção):
make server-worker-io    # S3/Silo, validação ffprobe, e-mails
make server-worker-cpu   # FFmpeg (compressão) e LibreOffice (DOCX/PDF)
make server-worker-ai    # Extração de áudio, transcrição e LLM

# Opcional — Celery Beat (retenção LGPD, limpeza de uploads abandonados e temporários, consolidação de uso):
make beat-dev
```

> [!TIP]
> **Windows:** no Windows nativo, o pool padrão `prefork` do Celery pode apresentar incompatibilidade. Passe `--pool=solo`:
> ```powershell
> poetry --directory apps/server run celery -A docflow.worker worker -Q io,cpu,ai --pool=solo --loglevel=info
> ```

Para testar rapidamente se o worker está respondendo via Redis:

```bash
cd apps/server && set -a && . ../../.env && set +a && \
  poetry run python -c "from docflow.worker import ping_worker; print(ping_worker.delay('ok').get(timeout=10))"
```

### 5.3. Frontend (`apps/web`)

```bash
# Via Makefile
make web-dev

# Ou diretamente
cd apps/web
pnpm run dev   # ou: npm run dev
```

Acesse `http://localhost:8443` no navegador.

### 5.4. Banco de Dados e Migrações (Alembic)

```bash
# Aplicar todas as migrações pendentes no banco configurado no .env raiz
make api-migrate

# Reverter a última migração ou gerar nova revisão (de dentro de apps/server)
cd apps/server
poetry run alembic downgrade -1
poetry run alembic revision --autogenerate -m "descricao_da_alteracao"
```

---

## 6. Provedores de IA em Desenvolvimento Local

Para desenvolver e rodar testes **sem consumir créditos** e **sem enviar dados reais a serviços externos** (em conformidade com a [Governança LGPD](./lgpd-governanca-dados.md) e `RN-15`):

- Mantenha no `.env` local:
  ```dotenv
  TRANSCRIPTION_PROVIDER=fake
  LLM_PROVIDER=fake
  ```
- Apenas quando precisar validar uma integração real de transcrição (`Deepgram Nova-3`) ou LLM (`Gemini 2.5 Flash`) em desenvolvimento:
  1. Utilize uma **chave pessoal/sandbox de desenvolvimento** no `.env` local (nunca a chave de produção do Infisical).
  2. Utilize **exclusivamente áudios/textos sintéticos ou anonimizados** (ex.: os casos de [`docs/modelos-documentos/evals/`](./modelos-documentos/evals/)).
  3. **Jamais** versione `.env` ou cole chaves em código, testes ou logs.

---

## 7. Contratos OpenAPI, Lint, Testes e Qualidade

### 7.1. Sincronização de Contratos (`contracts/openapi.json` → `apps/web`)

Sempre que alterar rotas, schemas ou códigos HTTP no backend (`apps/server`), regenere o contrato e o cliente TypeScript antes do commit:

```bash
# 1. Exportar/atualizar contracts/openapi.json a partir do FastAPI
poetry --directory apps/server run docflow-openapi

# 2. Regenerar o cliente tipado no frontend (apps/web/src/lib/api-schema.gen.ts)
npm --prefix apps/web run generate:api
```

### 7.2. Comandos de Verificação (Espelho exato do CI)

| Escopo | Comando no Makefile | Comandos equivalentes (CI / PowerShell) |
| :--- | :--- | :--- |
| **Backend completo** | `make server-check` | `poetry --directory apps/server run pip-audit --skip-editable`<br>`poetry --directory apps/server run bandit -q -r src -ll`<br>`poetry --directory apps/server run ruff check src tests`<br>`poetry --directory apps/server run mypy src`<br>`poetry --directory apps/server run lint-imports`<br>`poetry --directory apps/server run docflow-openapi --check`<br>`poetry --directory apps/server run pytest --cov=docflow --cov-report=term-missing` |
| **Frontend completo** | `make web-check` | `npm --prefix apps/web run generate:api:check`<br>`npm --prefix apps/web run format:check`<br>`npm --prefix apps/web run lint`<br>`npm --prefix apps/web run typecheck`<br>`npm --prefix apps/web run test`<br>`npm --prefix apps/web run build` |
| **E2E Frontend (Playwright)** | `make web-e2e` | `npm --prefix apps/web run test:e2e` *(na primeira vez, instale o Chromium com `npx -y @playwright/test@1.52.0 install chromium`)* |
| **Tudo (Web + Server)** | `make lint && make test` | Executa segurança, lint, contratos, tipagem, testes (cobertura mínima de 80% no domínio) e build. |
| **Infraestrutura IaC** | `make infra-check` | `make -C infra check` (`fmt`, `gitleaks`, `trufflehog`, `tflint`, `trivy`, `checkov`). Obrigatório antes de qualquer alteração em `infra/`. |

### 7.3. Pre-commit Hooks

Para executar automaticamente os checks de backend antes de cada `git commit`:

```bash
poetry --directory apps/server run pre-commit install
```

---

## 8. Gestão dos Serviços Docker Locais

```bash
make ps       # Ver status e healthchecks dos containers
make logs     # Acompanhar logs em tempo real
make restart  # Reiniciar containers mantendo dados
make down     # Parar containers preservando volumes (postgres, redis, silo)
make clean    # Parar containers e APAGAR todos os volumes locais (-v)
```

---

## 9. Troubleshooting Rápido (Ambiente Local)

| Problema | Causa Provável | Solução |
| :--- | :--- | :--- |
| **Porta já em uso (`5432`, `6379`, `8443`, `9000`)** | Outro PostgreSQL/Redis/MinIO local rodando na máquina | Pare o serviço local ou ajuste `POSTGRES_PORT`, `REDIS_PORT`, `SILO_API_PORT` no `.env` (e `PORT=3000` para o Vite). |
| **Erro ao subir `silo-setup` ou buckets ausentes no Silo** | `silo` demorou mais para inicializar ou volume antigo com outra senha | Rode `docker compose -f docker-compose.dev.yml --env-file .env up -d silo-setup` ou faça reset limpo com `make clean && make up`. |
| **Falha no worker: `ffprobe` / `ffmpeg` ou `soffice` ausente** | FFmpeg ou LibreOffice não instalado / fora do `PATH` | Instale FFmpeg (`apt install ffmpeg` / `brew install ffmpeg` / `winget install Gyan.FFmpeg`) e LibreOffice (`libreoffice-writer`) e reabra o terminal. |
| **CI falha em `Verify OpenAPI Schema Sync` ou `generate:api:check`** | Rotas/schemas do backend alterados sem regenerar contrato/cliente | Rode `poetry --directory apps/server run docflow-openapi` e `npm --prefix apps/web run generate:api` e inclua os arquivos atualizados no commit. |
| **Erro de CORS ou `ETag` ausente no upload multipart local** | Origem do Vite diferente ou Silo sem política CORS | Confirme `MINIO_API_CORS_ALLOW_ORIGIN="*"` em `docker-compose.dev.yml` e `CORS_ALLOWED_ORIGINS` no `.env` contendo `http://localhost:8443`. |
| **Banco de dados local inconsistente após trocar de branch** | Migrações divergentes no SQLite/Postgres local | Para SQLite: remova `apps/server/docflow.db` e rode `make api-migrate`. Para Docker Postgres: rode `make clean && make setup`. |
| **`poetry run pytest` falha por cobertura < 80%** | Código novo sem testes de domínio/unidade | Siga o fluxo TDD documentado em [`CONTRIBUTING.md`](../CONTRIBUTING.md) cobrindo casos normais e casos-limite. |
