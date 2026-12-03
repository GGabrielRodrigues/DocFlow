# DocFlow — Automatizador de Atas e Documentos Administrativos

O **DocFlow** é uma plataforma SaaS multi-instituição voltada para escolas e instituições públicas ou privadas, projetada para simplificar, padronizar e automatizar a criação, transcrição de reuniões, geração assistida por IA, validação e rastreabilidade de documentos institucionais — como **Atas**, **Ofícios** e **Prestações de contas**.

---

## Estrutura do Monorepo

O repositório está organizado como um monorepo contendo aplicações, contratos, infraestrutura e documentação:

```text
.
├── docs/                # Documentação de negócios e visão geral (requisitos, stack, backlog)
├── apps/
│   ├── web/             # Frontend em React 19 + TypeScript + Vite (com README.md + docs/)
│   └── server/          # Backend modular em Python 3.12+ (FastAPI + Celery, com README.md + docs/)
├── contracts/           # Contratos compartilhados da API OpenAPI (com README.md + docs/)
├── infra/               # Infraestrutura como Código — Terraform + Infisical + Docker (com README.md + docs/)
├── .github/             # Templates de Issues, Pull Requests e workflows de CI/CD
├── scripts/             # Scripts de automação local (setup em um comando em Bash e PowerShell)
├── docker-compose.dev.yml # Serviços locais de desenvolvimento (Postgres, Redis, Silo S3 e Mailpit)
├── .env.example         # Template de variáveis de ambiente para desenvolvimento local
├── Makefile             # Atalhos de automação local (make setup, make up, make lint, make test, etc.)
├── .editorconfig        # Padronização de formatação entre editores
├── .gitignore           # Regras globais de arquivos ignorados pelo Git
└── CONTRIBUTING.md      # Guia de contribuição, fluxo de branches, commits e PRs
```

### Descrição dos Módulos

| Diretório | Responsabilidade | Tecnologias Principais |
| :--- | :--- | :--- |
| [`apps/web`](./apps/web) | Interface web para usuários e administradores (gestão de mídias, editor de transcrições, geração/validação de documentos e auditoria). Contém o protótipo funcional demonstrativo. | React 19, TypeScript 5.7, Vite 8, Tailwind CSS v4 |
| [`apps/server`](./apps/server) | Monolito modular com API HTTP e processamento assíncrono em background (extração de áudio/vídeo com FFmpeg, transcrição com diarização e geração/revisão documental por LLM). | Python 3.12+, FastAPI, Celery, SQLAlchemy 2, PostgreSQL, Redis |
| [`contracts`](./contracts) | Especificações OpenAPI (`openapi.json`) exportadas pelo backend e utilizadas para geração de clientes tipados no frontend. | OpenAPI 3.1 |
| [`infra`](./infra) | Provisionamento e operação do servidor on-premise, object storage S3-compatível (Silo, fork do MinIO), banco de dados, proxy reverso e gestão de segredos. | Terraform (HCP Terraform), Infisical, Docker Compose, Silo |
| [`docs`](./docs) | Requisitos funcionais/não-funcionais, Architecture Decision Records (ADRs), modelagem de domínio, diretrizes de LGPD e [backlog de issues](./docs/backlog-issues.md). | Markdown, Mermaid |

---

## Como Rodar o Projeto Localmente

### Pré-requisitos

- **Node.js** 20.x ou superior (recomendado Node 22 LTS) e **pnpm** (ou **npm**)
- **Python** 3.12+ e **Poetry** *(para o módulo `apps/server`)*
- **Docker** e **Docker Compose v2** *(para serviços de apoio locais e `make infra-check`)*
- **FFmpeg / `ffprobe`** *(recomendado no `PATH` para validação, transcrição e compressão nos workers)* e **LibreOffice** *(para exportação PDF)*

### Setup Local em Um Comando

Para preparar `.env` e `apps/web/.env`, subir os serviços de apoio (**PostgreSQL 16**, **Redis 7**, **Silo S3** com buckets pré-criados e **Mailpit**), instalar dependências do frontend e backend e aplicar as migrações Alembic de uma só vez:

```bash
# Linux / macOS / WSL / Git Bash:
make setup
# (ou: ./scripts/setup-local.sh)
```

```powershell
# Windows (PowerShell):
.\scripts\setup-local.ps1
```

> Consulte o **[Guia de Desenvolvimento Local (`docs/guia-desenvolvimento-local.md`)](./docs/guia-desenvolvimento-local.md)** para o passo a passo completo de API, workers Celery (`io`, `cpu`, `ai`), Celery Beat, contratos OpenAPI, testes e troubleshooting.

### 1. Subindo Apenas os Serviços de Apoio Local (`docker-compose.dev.yml`)

```bash
# Cria automaticamente o .env a partir do .env.example e sobe os containers:
make up
```

Endereços locais dos serviços de apoio:
- **PostgreSQL**: `localhost:5432` (banco `docflow_dev`, usuário `docflow`)
- **Redis**: `localhost:6379`
- **Silo (API S3)**: `http://localhost:9000`
- **Silo (Web Console)**: `http://localhost:9001` (`silo_admin` / `silo_admin_dev_secret`)
- **Mailpit (Web UI de E-mails)**: `http://localhost:8025` (SMTP na porta `1025`)

Outros comandos úteis do [`Makefile`](./Makefile):
```bash
make setup        # Setup local completo em um comando
make ps           # Status dos containers locais
make logs         # Logs em tempo real dos containers locais
make down         # Para os containers mantendo os dados nos volumes
make clean        # Para os containers e apaga os volumes locais (-v)
make api-dev      # Aplica migrações e inicia a API FastAPI (http://localhost:8000/docs)
make worker-dev   # Inicia o worker Celery (filas io, cpu e ai)
make beat-dev     # Inicia o agendador Celery Beat (retenção e limpeza)
make web-dev      # Inicia o frontend Vite (http://localhost:8443)
make lint         # Executa segurança, lint, formatação, tipagem e checagem OpenAPI
make test         # Executa testes e build do frontend + testes com cobertura do backend
make web-e2e      # Executa testes end-to-end (Playwright) do frontend
make infra-check  # Roda a validação DevSecOps do Terraform em infra/
```

### 2. Executando o Frontend (`apps/web`)

1. Acesse o diretório da aplicação web e instale as dependências:
   ```bash
   cd apps/web
   pnpm install
   # ou: npm install
   ```

2. Inicie o servidor de desenvolvimento:
   ```bash
   pnpm run dev
   # ou: npm run dev
   ```

3. Abra no navegador em:
   ```text
   http://localhost:8443
   ```
   *(Para alterar a porta padrão `8443`, defina a variável `PORT`, ex.: `PORT=3000 pnpm run dev`).*

#### Credenciais de Demonstração do Protótipo (`apps/web`)

Você pode clicar em **"Acessar demonstração"** na tela inicial ou autenticar-se na instituição de exemplo (**Escola Municipal Horizonte**):

| Perfil | E-mail | Senha | Permissões Principais |
| :--- | :--- | :--- | :--- |
| **Administrador da instituição** | `marina@demo.com` | `demo123` | Acesso total, aprovação/devolução de documentos, edição da instituição e gestão de funcionários |
| **Funcionário** | `rafael@horizonte.edu.br` | `demo123` | Criação de documentos, envio para validação e consulta ao painel, modelos e auditoria |

#### Executando `apps/web` via Docker

```bash
docker build -t docflow-web ./apps/web
docker run --rm -p 8080:80 docflow-web
```
Acesse em `http://localhost:8080`.

---

## Documentação e Contribuição

- Consulte o **[Guia de Desenvolvimento Local (`docs/guia-desenvolvimento-local.md`)](./docs/guia-desenvolvimento-local.md)** (setup em um comando, API, workers, testes e troubleshooting) e o **[Runbook de Operação em Produção (`docs/runbook-operacao.md`)](./docs/runbook-operacao.md)** (deploy, rollback, rotação de segredos, backup/restore e incidentes).
- Consulte o [Backlog de Issues (`docs/backlog-issues.md`)](./docs/backlog-issues.md) para acompanhar o planejamento por milestones (`M0` a `M4`).
- Explore o [Catálogo de Modelos de Documentos Reais Anonimizados (`docs/modelos-documentos/README.md`)](./docs/modelos-documentos/README.md) e o conjunto de avaliação da IA (*Golden Dataset* em `docs/modelos-documentos/evals/`).
- Leia as diretrizes de [Governança de Dados e LGPD (`docs/lgpd-governanca-dados.md`)](./docs/lgpd-governanca-dados.md), o rascunho da [Política de Privacidade (`docs/politica-de-privacidade.md`)](./docs/politica-de-privacidade.md) e os [Termos de Uso (`docs/termos-de-uso.md`)](./docs/termos-de-uso.md).
- Leia o nosso [Guia de Contribuição (`CONTRIBUTING.md`)](./CONTRIBUTING.md) para conhecer as convenções de branches, commits (Conventional Commits) e abertura de Pull Requests.
