# Guia de desenvolvimento local

Como preparar, rodar, testar e depurar o DocFlow na sua máquina: frontend, API,
workers e os serviços de apoio em Docker. Para operar a produção, veja o
[Runbook](runbook-operacao.md).

> [!TIP]
> Para preparar tudo de uma vez: `make setup` no Linux, macOS, WSL ou Git Bash, ou
> `.\scripts\setup-local.ps1` no PowerShell.

## Como o ambiente local se organiza

Os serviços com estado rodam no Docker, pelo `docker-compose.dev.yml`. Frontend, API e
workers rodam direto na máquina, com recarga automática:

```mermaid
flowchart LR
  D["Navegador"]

  subgraph Host["Na sua máquina"]
    W["Vite<br/>localhost:8443"]
    A["API FastAPI<br/>localhost:8000"]
    K["Workers Celery e Beat"]
  end

  subgraph Docker["docker-compose.dev.yml"]
    PG[("PostgreSQL 16<br/>:5432")]
    RD[("Redis 7<br/>:6379")]
    SL[("Silo<br/>API :9000 · console :9001")]
    MP["Mailpit<br/>SMTP :1025 · interface :8025"]
  end

  D --> W
  W -->|REST| A
  W -->|envio direto| SL
  A --> PG & RD & SL & MP
  K --> RD & PG & SL & MP
```

## Pré-requisitos

| Ferramenta | Versão | Para quê | Conferir |
| :--- | :--- | :--- | :--- |
| Git | 2.40+ | Tudo | `git --version` |
| Docker com Compose v2 | Docker 24+ | Serviços de apoio e `make infra-check` | `docker compose version` |
| Node.js e npm | Node 22 LTS (mínimo 20) | Frontend, tipos da API e testes de ponta a ponta | `node -v && npm -v` |
| Python e Poetry | Python 3.12+, Poetry 1.8+ | Backend e workers | `python --version && poetry --version` |
| FFmpeg (`ffmpeg` e `ffprobe`) | Recente | Validação, extração de áudio e compressão | `ffprobe -version` |
| LibreOffice (`soffice`) | Opcional | Exportação de documentos para PDF | `soffice --version` |
| GNU Make | Opcional no Windows | Atalhos do `Makefile` | `make --version` |

## Preparar o ambiente

```bash
make setup                  # ou ./scripts/setup-local.sh
```

```powershell
.\scripts\setup-local.ps1   # Windows
```

O setup:

1. Confere os pré-requisitos e avisa se faltar FFmpeg ou LibreOffice.
2. Cria o `.env` da raiz e o `apps/web/.env` a partir dos exemplos, sem sobrescrever
   os existentes.
3. Sobe os serviços de apoio e espera ficarem saudáveis. O contêiner `silo-setup` cria
   os buckets `media-raw`, `media-processed` e `documents` (com versionamento) e o
   usuário da aplicação.
4. Instala as dependências do frontend e do backend.
5. Aplica as migrações no PostgreSQL local.

Para preparar só uma parte, use `--skip-docker`, `--skip-server` ou `--skip-web` (no
PowerShell, `-SkipDocker`, `-SkipServer` ou `-SkipWeb`).

## Endereços e credenciais locais

> [!IMPORTANT]
> Estas credenciais existem só no `.env.example` e no `docker-compose.dev.yml`, para
> desenvolvimento. Nunca as reutilize em produção.

| Serviço | Endereço | Credenciais | Observação |
| :--- | :--- | :--- | :--- |
| Frontend | `http://localhost:8443` | — | Outra porta com `PORT=3000` |
| API | `http://localhost:8000` | — | `/docs` com `DOCFLOW_DEBUG=true` (o `make api-dev` já liga) |
| PostgreSQL | `localhost:5432` | banco `docflow_dev`, usuário `docflow`, senha `docflow_dev_secret` | Registra consultas acima de 500 ms |
| Redis | `localhost:6379` | senha `docflow_redis_dev_secret` | Fila do Celery, sessões e limites de taxa |
| Silo (API S3) | `http://localhost:9000` | `docflow_app_dev` / `docflow_app_dev_secret` | Aceita qualquer origem (CORS) |
| Silo (console) | `http://localhost:9001` | `silo_admin` / `silo_admin_dev_secret` | Para inspecionar buckets e objetos |
| Mailpit | `http://localhost:8025` (SMTP em 1025) | — | Recebe todos os e-mails enviados localmente |

Com a API de verdade, o banco começa vazio: crie a sua instituição pela tela de
cadastro. Os usuários de demonstração `marina@demo.com` e `rafael@horizonte.edu.br`
(senha `demo123`) só existem no modo de dados simulados do frontend
(`VITE_DATA_SOURCE=mock`).

## Rodar no dia a dia

Abra um terminal para cada parte em que for trabalhar.

### API

Os alvos `make api-*` e `make worker-dev` carregam o `.env` da raiz — `DATABASE_URL`,
`REDIS_URL`, `S3_*`, `CORS_ALLOWED_ORIGINS`, `WEB_BASE_URL` —, os mesmos nomes do
Terraform:

```bash
make api-dev   # aplica as migrações e sobe a API em http://localhost:8000
```

```powershell
$env:DOCFLOW_DEBUG = "true"
poetry --directory apps/server run docflow-api   # sem .env carregado: SQLite e armazenamento em memória
```

- `GET /health` responde `{"status": "ok", "service": "docflow-api"}`.
- `GET /metrics` traz as métricas no formato do Prometheus.
- `GET /docs` abre a documentação interativa, com `DOCFLOW_DEBUG=true`.

### Workers e rotinas agendadas

```bash
make worker-dev          # um worker para as três filas

# ou um por fila, como em produção
make server-worker-io    # validação de mídia, e-mails, rotinas
make server-worker-cpu   # compressão e exportação DOCX/PDF
make server-worker-ai    # transcrição e geração

make beat-dev            # rotinas agendadas: retenção, limpezas, consumo
```

> [!TIP]
> No Windows nativo, o pool padrão do Celery pode falhar. Use `--pool=solo`:
>
> ```powershell
> poetry --directory apps/server run celery -A docflow.worker worker -Q io,cpu,ai --pool=solo --loglevel=info
> ```

Para conferir se o worker responde:

```bash
cd apps/server && set -a && . ../../.env && set +a && \
  poetry run python -c "from docflow.worker import ping_worker; print(ping_worker.delay('ok').get(timeout=10))"
```

### Frontend

```bash
make web-dev   # ou: npm --prefix apps/web run dev
```

### Migrações

```bash
make api-migrate                                           # aplica as pendentes

cd apps/server
poetry run alembic downgrade -1                            # desfaz a última
poetry run alembic revision --autogenerate -m "descricao"  # cria uma nova
```

## IA em desenvolvimento

Para trabalhar sem gastar créditos e sem mandar dados a serviços externos, mantenha os
provedores simulados no `.env` (é o padrão do `.env.example`):

```dotenv
TRANSCRIPTION_PROVIDER=fake
LLM_PROVIDER=fake
```

Para testar a integração real com o Deepgram ou o Gemini:

1. Use uma chave pessoal de desenvolvimento no `.env` local, nunca a de produção.
2. Use só áudios e textos sintéticos ou anonimizados, como os dos
   [casos de avaliação](modelos-documentos/evals/README.md).
3. Nunca faça commit do `.env` nem cole chaves em código, testes ou logs.

## Contrato, lint e testes

### Contrato da API

Depois de mudar rotas ou schemas no backend, regenere o contrato e os tipos do
frontend antes do commit:

```bash
poetry --directory apps/server run docflow-openapi   # atualiza contracts/openapi.json
npm --prefix apps/web run generate:api               # atualiza api-schema.gen.ts
```

### Verificações

Os alvos do `Makefile` rodam o mesmo que o CI:

| Alvo | O que roda |
| :--- | :--- |
| `make server-check` | `pip-audit`, Bandit, Ruff, Mypy, `lint-imports`, `docflow-openapi --check` e Pytest com cobertura |
| `make web-check` | `generate:api:check`, `format:check`, `lint`, `typecheck`, `test` e `build` |
| `make web-e2e` | Playwright; na primeira vez, instale o Chromium com `npx -y @playwright/test@1.52.0 install chromium` |
| `make lint` e `make test` | Lint e testes da web e do backend |
| `make infra-check` | `make -C infra check`; obrigatório antes de mudar `infra/` |

O Pytest exige pelo menos 80% de cobertura.

Para rodar as verificações do backend a cada commit:

```bash
poetry --directory apps/server run pre-commit install
```

## Serviços do Docker

```bash
make ps       # estado e saúde dos contêineres
make logs     # logs em tempo real
make restart  # reinicia mantendo os dados
make down     # para, preservando os volumes
make clean    # para e APAGA os volumes locais
```

## Problemas comuns

| Problema | Causa provável | Solução |
| :--- | :--- | :--- |
| Porta ocupada (5432, 6379, 8443, 9000) | Outro PostgreSQL, Redis ou MinIO rodando | Pare o serviço ou mude `POSTGRES_PORT`, `REDIS_PORT` ou `SILO_API_PORT` no `.env` (e `PORT` para o Vite) |
| Buckets ausentes no Silo | O Silo demorou a subir, ou o volume é de outra senha | `docker compose -f docker-compose.dev.yml --env-file .env up -d silo-setup`, ou `make clean && make up` |
| Worker sem `ffprobe`, `ffmpeg` ou `soffice` | FFmpeg ou LibreOffice fora do `PATH` | Instale (`apt install ffmpeg libreoffice-writer`, `brew install ffmpeg`, `winget install Gyan.FFmpeg`) e reabra o terminal |
| CI falha no contrato da API | Backend mudou sem regenerar o contrato ou os tipos | Rode os dois comandos de [Contrato da API](#contrato-da-api) e faça commit dos arquivos |
| Erro de CORS ou `ETag` ausente no envio | Origem do Vite fora da lista | Confira `CORS_ALLOWED_ORIGINS` no `.env` com `http://localhost:8443` |
| Banco inconsistente depois de trocar de branch | Migrações de outra branch aplicadas | SQLite: apague `apps/server/docflow.db` e rode `make api-migrate`. PostgreSQL: `make clean && make setup` |
| Pytest falha por cobertura abaixo de 80% | Código novo sem teste | Escreva os testes seguindo o [Como contribuir](../CONTRIBUTING.md) |

## Referências

- Issues: DOC-15, WK-10
