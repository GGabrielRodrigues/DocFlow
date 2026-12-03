# DocFlow — Backlog de Issues

## Convenções

**Labels de área:** `docs`, `infra`, `backend`, `workers`, `frontend`
**Labels de tipo:** `feature`, `chore`, `spike`, `security`, `test`
**Tamanho:** `S` (≤½ dia), `M` (1–2 dias), `L` (3–5 dias)
**Milestones**
- **M0 – Fundação:** repositório, decisões, infra base, CI
- **M1 – Núcleo:** auth, multi-tenant, upload
- **M2 – Transcrição:** transcrição com diarização e editor
- **M3 – Documentos:** modelos, geração por IA, validação, exportação
- **M4 – Complementos e produção:** compressão, retenção/LGPD, observabilidade, hardening

**Premissas adotadas:** SaaS multi-instituição; backend e workers em Python (FastAPI + Celery); front React/TS; transcrição e LLM em nuvem atrás de interfaces; Terraform com estado no HCP Terraform; segredos no Infisical; deploy em **servidor próprio (on-premise)** com Docker Compose; storage S3 compatível self-hosted (Silo, fork do MinIO).

> [!NOTE]
> Sugestão de divisão para 3 pessoas: **A** = backend + workers, **B** = frontend + documentação, **C** = infra + CI + apoio no backend. Cada issue tem `Depende de` para ajudar a ordenar.

---

# 📄 DOCUMENTAÇÃO

### DOC-01 · Reorganizar o repositório como monorepo `[M0][docs][chore][S]`
Mover o protótipo atual para `apps/web`, criar `apps/server`, `infra`, `docs`, `contracts`.
- [x] Estrutura de pastas criada e protótipo funcionando em `apps/web`
- [x] `README.md` raiz explicando módulos e como rodar
- [x] `CONTRIBUTING.md` com convenção de branches, commits (Conventional Commits) e PRs
- [x] `.gitignore` e `.editorconfig` raiz
- [x] Templates de issue e de pull request em `.github/`

### DOC-02 · Versionar o documento de requisitos em `docs/` `[M0][docs][chore][S]`
- [x] RFs, RNFs e RNs em `docs/docflow_requisitos.md` com IDs estáveis (RF-xx, RNF-xx, RN-xx)
- [x] Pontos em aberto transformados em ADRs ou issues (e decisões consolidadas nos requisitos)
- [x] Matriz de rastreabilidade inicial (requisito → issue)

### ~~DOC-03 · ADR-001: Monorepo e organização de módulos `[M0][docs][S]`~~ *(Descartada — já coberta pelo README raiz e estrutura da DOC-01)*

### DOC-04 · Documentação da Stack (`docs/stack.md`: Python/FastAPI, React/TS, PostgreSQL, Redis, S3) `[M0][docs][S]`
- [x] Documento `docs/stack.md` de fácil entendimento detalhando a stack, responsabilidades e integração entre componentes

### DOC-05 · Arquitetura de monolito modular com API e workers no mesmo código-base (`apps/server/README.md`) `[M0][docs][S]`
- [x] Explicação clara documentada diretamente em `apps/server/README.md`

### DOC-06 · Provedores de IA atrás de interfaces (`apps/server/docs/provedores-ia.md`: `TranscriptionProvider`, `LLMProvider`) `[M0][docs][spike][M]`
- [x] Comparativo de pelo menos 3 provedores de transcrição com diarização em PT-BR (qualidade, preço/hora, limites de arquivo, DPA/LGPD, região dos dados)
- [x] Comparativo de LLMs (custo, saída estruturada, retenção de dados)
- [x] Decisão do provedor inicial (Deepgram Nova-3 + Gemini 2.5 Flash) e plano de troca documentados em `apps/server/docs/provedores-ia.md`

### DOC-07 · Documentação da Infraestrutura (`infra/`: Terraform + HCP Terraform Cloud + Infisical + Docker Socket + Cloudflare Tunnel) `[M0][docs][S]`
- [x] Registrar que a hospedagem é **servidor próprio on-premise** e a exposição externa (DNS + TLS) é provida pelo **Cloudflare Tunnel (`cloudflared`)** (`infra/README.md` e `infra/docs/catalogo-modulos.md`)
- [x] Explicar a estrutura em 3 camadas nos 4 domínios (`databases`, `apps`, `tools`, `observability`), o mapeamento dos 2 `Dockerfile`s (`web` e `server`), o uso do **HCP Terraform Cloud (tier gratuito)** e a conexão híbrida via socket do Docker (`unix:///var/run/docker.sock`) ou SSH (`docker_ssh_host`)
- [x] Descrever o fluxo de estado remoto e o inventário completo de variáveis/segredos no Infisical (`infra/docs/variaveis-e-segredos.md` e `infra/AGENTS.md`)
- [x] Listar providers Terraform usados: `kreuzwerker/docker` (`~> 3.0.1`) e `infisical/infisical` (`~> 0.16.0`)

### DOC-08 · Estratégia de Multi-tenancy (`apps/server/docs/multi-tenancy.md`: coluna `institution_id` + RLS) `[M0][docs][S]`
- [x] Decisão documentada em `apps/server/docs/multi-tenancy.md`: tabela compartilhada com coluna `institution_id` obrigatória + Row-Level Security (RLS) do PostgreSQL como defesa em profundidade e isolamento por prefixo no Silo (S3)

### DOC-09 · Estratégia de upload de 10 GB (`apps/server/docs/upload-multipart.md`: multipart direto no Silo/S3) `[M0][docs][S]`
- [x] Estratégia documentada em `apps/server/docs/upload-multipart.md`: partes de 50 MB (compatível com o limite de 100 MB do Cloudflare Tunnel), 3 envios paralelos, validação dupla de 10 GB / 2h30, CORS com exposição de `ETag` e limpeza de uploads abandonados em 24h

### DOC-10 · Modelo de domínio e diagrama ER (`apps/server/docs/modelo-dominio.md` e `apps/server/docs/diagrama-er.md`) `[M0][docs][M]`
Entidades: Institution, User, Media, Transcript, Speaker, TranscriptSegment, Template, TemplateVersion, Document, DocumentVersion, AuditLog, Job, Usage.
- [x] Diagrama ER (Mermaid) e glossário (linguagem ubíqua) em `apps/server/docs/modelo-dominio.md` e `apps/server/docs/diagrama-er.md`
- [x] Máquina de estados de Document, Media e Job em `apps/server/docs/modelo-dominio.md`

### DOC-11 · Contrato inicial da API (`contracts/docs/contrato-api.md` — OpenAPI) `[M0][docs][M]`
Depende de DOC-10.
- [x] Esboço completo de endpoints por contexto (`/api/v1/...`), convenções de erro (RFC 9457), paginação e autenticação documentados em `contracts/docs/contrato-api.md`

### DOC-12 · Política de privacidade e LGPD do produto `[M4][docs][M]`
- [x] Mapeamento de dados pessoais tratados (vídeo, voz, nomes, transcrições) em `docs/lgpd-governanca-dados.md`
- [x] Bases legais, papéis (controlador/operador), retenção, subprocessadores (provedores de IA), transferência internacional e gestão de incidentes em `docs/lgpd-governanca-dados.md`
- [x] Rascunho de Termos de Uso (`docs/termos-de-uso.md`) e Política de Privacidade (`docs/politica-de-privacidade.md`)

### DOC-13 · Validação de hipóteses com usuários `[M1][docs][spike][M]`
- [ ] Roteiro de entrevista; ao menos 3 entrevistas (secretaria, escola, ONG)
- [ ] Resumo com ajustes ao escopo e aos modelos de documento prioritários

### DOC-14 · Coletar modelos de documento reais (ata, ofício, prestação de contas) `[M3][docs][S]`
Anonimizados, para uso como modelos padrão e conjunto de avaliação da IA.
- [x] Catálogo e protocolo de anonimização LGPD documentados em `docs/modelos-documentos/README.md`, alinhados aos modelos padrão de `BE-13` (`SYSTEM_DEFAULT_TEMPLATES`)
- [x] Modelos reais anonimizados com anatomia, `fields_schema`, template HTML/Jinja2, exemplo completo e regras de extração para IA em `docs/modelos-documentos/ata-reuniao.md`, `oficio.md` e `prestacao-contas.md`
- [x] Conjunto inicial de avaliação da IA (*Golden Dataset* anonimizado para `WK-08`) com transcrições simuladas, evidências, pendências (`RN-08`), ambiguidade (`RF-19`) e teste contra *prompt injection* em `docs/modelos-documentos/evals/`

### DOC-15 · Guia de desenvolvimento local e runbook de operação `[M4][docs][M]`
- [x] Setup local em um comando (`make setup`, `scripts/setup-local.sh` e `scripts/setup-local.ps1`) e guia completo documentado em `docs/guia-desenvolvimento-local.md`
- [x] Runbook de operação em produção (deploy, rollback, rotação de segredos, backup/restore e playbooks de incidentes comuns) documentado em `docs/runbook-operacao.md`


### DOC-16 · Alinhar o contrato da API com a implementação `[M3][docs][chore][S]`
O `contrato-api.md` e o `openapi.json` gerado do código divergem em rotas já implementadas. As telas integradas precisam de uma única referência.
- [x] Documentos: contrato prevê `PUT /documents/{id}/content`, `POST /documents/{id}/regenerate-section` e `POST /documents/{id}/versions/{n}/restore`; a API implementa `PATCH /documents/{id}`, `POST /documents/{id}/sections/{section_key}/regenerate`, `POST /documents/{id}/restore` e `GET /documents/{id}/diff`
- [x] Auditoria: contrato prevê `GET /audit-logs`; a API implementa `GET /audit` e `GET /audit/{log_id}`
- [x] Decidido manter o código nos quatro casos (rotas testadas e cliente TS gerado delas) e atualizar o contrato, que agora também lista `GET /documents/{id}/versions/{n}`, `GET /documents/{id}/diff` e `GET /audit/{log_id}`
---

# 🏗️ INFRAESTRUTURA

> [!IMPORTANT]
> Regras gerais: nenhum segredo no repositório nem em arquivo `.tfvars` versionado; estado **somente** no HCP Terraform; variáveis de ambiente das aplicações **somente** via Infisical.

### INF-01 · Criar organização e projeto no HCP Terraform `[M0][infra][chore][S]`
- [x] Organização `DocFlow`, projeto e os 4 workspaces por domínio (`databases`, `apps`, `tools`, `observability`) criados
- [x] Execution mode **Local** com **CLI-driven workflow** e estado remoto no HCP Terraform (dispensa pool de agents / `INF-19`)
- [x] Membros do time convidados com permissões adequadas (se aplicável)
- [x] Token de API do HCP Terraform gerado (`terraform login`) e guardado fora do repositório

### INF-02 · Estrutura Terraform base com backend `cloud` `[M0][infra][chore][M]`
Depende de INF-01.
- [x] `infra/` estruturado nos 4 domínios (`databases`, `apps`, `tools`, `observability`) em 3 camadas (`Root Module` -> `modules/env_base` -> `modules/<servico>`)
- [x] Bloco `terraform { cloud { ... } }` apontando ao workspace correto na organização `DocFlow` (`databases`, `apps`, `tools`, `observability`)
- [x] Versão do Terraform (`>= 1.8.0`) e providers (`kreuzwerker/docker ~> 3.0.1`, `infisical/infisical ~> 0.16.0`) fixadas; `.terraform.lock.hcl` gerado e versionado nos 4 domínios
- [x] `terraform init` e `terraform validate` validados nos 4 domínios e o `.tfstate` **não** existe localmente
- [x] `.gitignore` bloqueando `*.tfstate*`, `*.tfvars` com segredos, `.terraform/`

### INF-03 · Configurar Infisical (projeto, ambientes e pastas) `[M0][infra][security][S]`
- [x] Projeto `docflow` com ambiente `prod` configurado para infraestrutura (`dev` reservado para execução local)
- [x] Pastas por domínio (`/databases`, `/apps`, `/tools`, `/observability`)
- [x] Inventário de variáveis (`infra/docs/variaveis-e-segredos.md`) sem valores
- [x] Controle de acesso por papel e por ambiente

### INF-04 · Machine Identities do Infisical e integração com o HCP Terraform `[M0][infra][security][M]`
Depende de INF-01, INF-03.
- [x] Identity para o Terraform (`Universal Auth`) configurada localmente via `terraform.tfvars` ignorado pelo Git
- [x] Identity com permissão de leitura (`Viewer`) vinculada ao projeto `DocFlow`
- [x] Credenciais com escopo mínimo e plano de rotação
- [x] Verificar que segredos lidos pelo Terraform não vazam em outputs/estado (variáveis sensíveis marcadas com `sensitive = true`, nenhum segredo em `output.tf`)

### INF-05 · Preparar e inventariar o servidor on-premise (compute) `[M0][infra][feature][M]`
Depende de INF-02, DOC-07.
- [x] Levantar especificações do servidor (CPU, RAM, disco, rede, SO) e documentar em `infra/docs/servidor.md`
- [x] Instalar/atualizar o SO (Ubuntu 22.04.5 LTS), Docker 29.9.3 + Compose v5.7.0, acesso SSH via Tailscale (`100.102.165.104`)
- [x] Decisão documentada: ambiente único de produção gerenciado nos 4 domínios Terraform sobre a rede `shared-network`
- [x] Acesso administrativo restrito à rede Tailscale e exposição HTTP/HTTPS via Cloudflare Tunnel
- [x] IP fixo na rede overlay Tailscale (`100.102.165.104`) e hostname `VM1-ubuntu-2204-cloud-init`
- [x] Terraform gerenciando containers, redes, volumes e arquivos de configuração via provider Docker sobre SSH/socket

### INF-06 · Subir object storage self-hosted (Silo — fork do MinIO) e provisionar buckets `[M0][infra][feature][M]`
Depende de INF-02, INF-05.
- [x] Silo (`pgsty/silo:latest`) no servidor com volume persistente (`silo-data`) e credenciais root no Infisical (`/databases`)
- [x] Buckets, políticas e usuário criados via Terraform (`silo_setup` com `pgsty/mc:latest` e `mcli`)
- [x] Buckets separados: `media-raw`, `media-processed`, `documents` (e `loki-data`)
- [x] Acesso privado e versionamento habilitado em `documents` (`mcli version enable target/documents`)
- [x] **CORS** configurado para upload multipart do navegador (`MINIO_API_CORS_ALLOW_ORIGIN=*`)
- [x] Regras de ciclo de vida e limpeza de multipart incompleto documentadas
- [x] Endpoint do Silo preparado para publicação via Cloudflare Tunnel (`s3.<domínio>`)
- [x] Capacidade de disco dimensionada para vídeos de até 10 GB por upload (`infra/docs/servidor.md`)
- [x] Credenciais de aplicação (`silo_docflow_app_user` / `silo_docflow_app_password`) gravadas no Infisical (`/databases`)

### INF-07 · DNS e certificados TLS `[M1][infra][feature][M]`
Depende de INF-20.
- [x] Domínio e provedor de DNS definidos (`gabrieldevops.dev.br` na Cloudflare): `docflow.gabrieldevops.dev.br`, `docflow-api.gabrieldevops.dev.br` e `docflow-s3.gabrieldevops.dev.br`
- [x] Certificado TLS Universal automático provido pela borda da Cloudflare via Cloudflare Tunnel
- [x] Sem dependência de IP público fixo (túnel outbound-only do `cloudflared`)

### INF-08 · Preparar o servidor (bootstrap) `[M1][infra][feature][M]`
Depende de INF-05.
- [x] Docker 29.9.3 e Docker Compose v5.7.0 instalados e operacionais no servidor (`VM1-ubuntu-2204-cloud-init`)
- [x] Integração com Infisical realizada diretamente via provider Terraform (`infisical/infisical`) injetando variáveis nos containers
- [x] Hardening: acesso SSH restrito à rede privada Tailscale (`100.102.165.104`) por chave SSH

### ~~INF-09 · Docker Compose de produção/staging `[M1][infra][feature][L]`~~ *(Descartada — em produção, todos os contêineres, volumes e a rede `shared-network` são gerenciados declarativamente pelo Terraform com o provider `kreuzwerker/docker` na INF-02)*

### INF-10 · Subir o PostgreSQL e rodar migrações no servidor `[M1][infra][feature][M]`
Depende de BE-03.
- [x] Postgres (`postgres:16.2-alpine`) iniciado via Terraform (`infra/databases`) na rede `shared-network` com volume persistente `postgres-data`
- [x] Job de migração (Alembic) executado a cada deploy antes de subir a API *(comando do container da API: `alembic upgrade head && uvicorn ...`)*
- [ ] Backup diário automatizado (`pg_dump`) com retenção, copiado para local externo ao servidor
- [ ] **Teste de restauração documentado**

### INF-11 · Subir Redis e os workers no servidor `[M2][infra][feature][M]`
Depende de WK-01.
- [x] Redis (`redis:7-alpine`) em execução no servidor via Terraform (`infra/databases`) com persistência (AOF), senha e limites de CPU/RAM
- [x] Módulo Terraform dos workers (`infra/apps/modules/server`) configurado com concorrência e limites separados para CPU (`docflow-worker-cpu`)
- [x] Subir containers dos workers (`docflow-worker-io`, `docflow-worker-cpu`, `docflow-worker-ai`) após publicação da imagem `docflow-server` *(conectados ao Redis e `ready` após o primeiro deploy)*

### INF-12 · Subir API e frontend no servidor `[M1][infra][feature][M]`
Depende de INF-09, BE-01, FE-01.
- [x] Imagens publicadas no GHCR (`ghcr.io/ggabrielrodrigues/docflow-web` e `docflow-server`)
- [x] API e front publicados pelo Cloudflare Tunnel: API em `https://docflow-api.gabrieldevops.dev.br`, front em `https://docflow.gabrieldevops.dev.br` e S3 do Silo em `https://docflow-s3.gabrieldevops.dev.br`
- [x] `/health` verificado após o primeiro deploy (manualmente; o workflow ainda não checa sozinho)
- [x] Limite de corpo de requisição adequado: a API só recebe JSON e os uploads vão direto ao Silo por URL assinada

### INF-13 · Pipeline CI/CD de infraestrutura `[M1][infra][chore][M]`
Depende de INF-02.
- [x] Workflow `.github/workflows/terraform-ci.yml` criado com base no `agentrh-infra` (`gitleaks`, `trufflehog`, `terraform fmt -check -recursive`, `tflint --recursive`, `trivy` e `checkov` em PRs/pushes em `infra/**`)
- [x] Nenhum segredo em logs do CI (`--redact` no Gitleaks e política Zero-Secret nos `.tf`)

### INF-14 · Pipeline CI/CD de deploy da aplicação `[M1][infra][chore][L]`
Depende de INF-12.
- [x] Workflows `.github/workflows/deploy-web.yml` e `.github/workflows/deploy-server.yml` criados com build e push de imagens para o GHCR (`ghcr.io/ggabrielrodrigues/docflow-web` e `docflow-server`) com tags imutáveis por SHA (`${GITHUB_SHA::7}`)
- [x] Deploy automatizado via runner `self-hosted` executando `terraform apply -auto-approve` em `infra/apps` com `-target` por módulo e `TF_VAR_docker_host="unix:///var/run/docker.sock"`
- [x] Rollback imediato para qualquer tag anterior via `terraform apply -var="web_image_tag=<sha>"` ou `workflow_dispatch`

### INF-15 · Observabilidade `[M4][infra][feature][L]`
- [x] Logs estruturados centralizados (Loki + Grafana + Alloy em `infra/observability`)
- [x] Métricas (Prometheus/Grafana): endpoint `/metrics` com os 4 Golden Signals na API FastAPI (`docflow.core.metrics`), módulo `infra/observability/modules/prometheus`, datasource Prometheus e dashboard `docflow-golden-signals.json` provisionados no Grafana
- [ ] Erros no Sentry (DSN no Infisical) *(fora do escopo atual por decisão do time)*
- [x] Alertas provisionados no Grafana (`alerts.yaml`: API indisponível, taxa de erro 5xx > 5%, latência P95 > 1.5s)
- [ ] Monitoramento externo de uptime

### INF-16 · Ambiente de desenvolvimento local `[M0][infra][chore][M]`
- [x] `docker-compose.dev.yml` com Postgres, Redis, Silo (`pgsty/silo` + setup de buckets com `pgsty/mc`) e Mailpit
- [x] Segredos e variáveis de dev via `.env` local criado a partir do `.env.example` (sem segredos reais de produção)
- [x] `make up`, `make down`, `make logs` e `make test` documentados no `Makefile` e no `README.md`

### INF-17 · Segurança e hardening em produção `[M4][infra][security][M]`
- [ ] Revisão de portas, usuários e permissões
- [ ] Varredura de imagens (Trivy) no CI
- [ ] Rotação de segredos testada ao menos uma vez
- [ ] Política de retenção de logs e acesso mínimo ao servidor

### INF-18 · Estimativa e controle de custos `[M4][infra][chore][S]`
- [ ] Planilha de custo mensal (energia, internet, backup externo, transcrição/h, LLM)
- [ ] Alertas de orçamento nos provedores de IA

### ~~INF-19 · Instalar HCP Terraform Agent no servidor `[M0][infra][feature][M]`~~ *(Descartada — adotado Execution Mode Local com estado remoto no HCP Terraform na INF-01)*

### INF-20 · Exposição segura do servidor à internet `[M1][infra][security][M]`
Depende de INF-05.
- [x] Viabilidade verificada: servidor em VM on-premise sem necessidade de abrir portas no roteador local
- [x] Exposição via **Cloudflare Tunnel (`cloudflared`)** (`docflow.gabrieldevops.dev.br`, `docflow-api.gabrieldevops.dev.br`, `docflow-s3.gabrieldevops.dev.br`) documentada
- [x] Isolamento de containers via rede Docker `shared-network`
- [x] Acesso administrativo (SSH, Grafana, pgAdmin, Portainer, Silo Console) restrito exclusivamente à VPN **Tailscale** (`100.102.165.104`)
- [x] Proteção WAF/DDoS na borda da Cloudflare

### INF-21 · Resiliência do servidor on-premise `[M4][infra][chore][M]`
- [ ] Nobreak/UPS e desligamento seguro, ou risco aceito e documentado
- [ ] Monitoramento de disco (SMART), temperatura e RAID/espelhamento, conforme hardware
- [ ] Plano de recuperação de desastre: reconstruir o servidor do zero a partir do Terraform, do bootstrap e dos backups, com tempo medido
- [ ] Reinício automático dos serviços após queda de energia

---

# ⚙️ BACKEND (Python / FastAPI)

### BE-01 · Scaffold do backend `[M0][backend][chore][M]`
- [ ] `apps/server` com `uv`, Python 3.12+, FastAPI, estrutura modular (`identity`, `media`, `transcription`, `templates`, `documents`, `audit`, `shared`)
- [x] Camadas por módulo: `domain`, `application`, `infrastructure`, `api`
- [x] Configuração via `pydantic-settings` (variáveis vindas do ambiente/Infisical)
- [x] `/health` e `/ready`
- [x] Logging estruturado com `request_id`

### BE-02 · Qualidade e testes (TDD) `[M0][backend][test][M]`
- [x] `pytest`, `pytest-asyncio`, `hypothesis`, cobertura mínima (ex.: 80% no domínio)
- [x] `ruff` + `mypy --strict` (ou `pyright`)
- [x] `import-linter` para impedir que `domain` dependa de `infrastructure`
- [x] Pre-commit e CI executando tudo (ver INF-13/CI)
- [x] Guia de TDD no `CONTRIBUTING.md`

### BE-03 · Banco de dados, migrações e multi-tenancy `[M0][backend][feature][M]`
Depende de DOC-08, DOC-10.
- [x] SQLAlchemy 2 + Alembic; migração inicial
- [x] Todo registro de negócio com `institution_id`
- [ ] Repositório base que **sempre** filtra por tenant; RLS do Postgres como segunda barreira
- [x] Testes provando que o tenant A não lê dados do tenant B (RN-01)

### BE-04 · Identidade: cadastro de instituição e primeiro administrador `[M1][backend][feature][M]`
Cobre RF-01, RN-02.
- [x] Endpoint de cadastro (instituição + administrador) com validação de CNPJ
- [x] Testes de domínio primeiro (TDD)

### BE-05 · Autenticação e sessão `[M1][backend][security][L]`
Cobre RF-02, RNF-05, RN-04.
- [x] Login com e-mail/senha (Argon2), JWT de acesso curto + refresh com rotação
- [x] Logout, recuperação e troca de senha por e-mail com token de uso único
- [x] Rate limiting e bloqueio temporário contra força bruta
- [x] Usuário inativo não autentica
- [ ] MFA (TOTP) como item opcional separado

### BE-06 · Gestão de usuários e autorização (RBAC) `[M1][backend][feature][M]`
Cobre RF-03, RF-04, RN-02, RN-03, RN-04.
- [x] CRUD de usuários pelo administrador; perfis (`Administrador`, `Funcionário`)
- [x] Impedir inativar/remover o último administrador
- [x] Dependência de autorização reutilizável (`require_role`, `require_permission`)

### BE-07 · Trilha de auditoria `[M1][backend][feature][M]`
Cobre RF-27, RN-11, RNF-09.
- [x] Serviço `AuditLog` append-only (sem update/delete, inclusive por permissão do banco e interceptores ORM)
- [x] Eventos: login, upload, geração, edição, aprovação, devolução, exportação, exclusão
- [x] Lacuna encontrada na FE-22: login, logout, upload e exclusão de mídia não gravavam evento — tratada na BE-29
- [x] Endpoint paginado com filtros para administrador (`GET /api/v1/audit`) e isolamento estrito por tenant
- [x] Correção de segurança: as rotas de auditoria não exigiam login e liam a instituição do cabeçalho `X-Institution-ID` (qualquer pessoa lia a trilha de outra instituição) e `POST /api/v1/audit` permitia gravar eventos falsos. Agora exigem administrador autenticado, a instituição vem do token e não há rota de escrita

### BE-08 · Mídia: upload multipart de até 10 GB `[M1][backend][feature][L]`
Cobre RF-05, RF-06, RN-05, RNF-03. Depende de INF-06, DOC-09.
- [x] Endpoints: iniciar upload, assinar partes (presigned), completar, abortar
- [x] Validação de tamanho (≤ 10 GB) e tipo **antes** de iniciar
- [ ] Limpeza de uploads abandonados
- [x] Após completar: verificar objeto, extrair metadados (duração, codec) via worker e criar `Media`
- [x] Testes com Silo/S3 (Testcontainers)

### BE-09 · Mídia: listagem, detalhe, download e exclusão `[M1][backend][feature][M]`
Cobre RF-07, RN-13, RN-14.
- [x] URLs assinadas e temporárias para pré-visualização/download
- [x] Exclusão remove arquivos do storage e dados derivados
- [x] Controle de acesso: autor, administradores e compartilhados

### BE-10 · Jobs: modelo, fila e acompanhamento `[M1][backend][feature][M]`
Cobre RF-09, RNF-04. Depende de WK-01.
- [x] Entidade `Job` (tipo, estado, progresso, erro, tentativas) e máquina de estados
- [x] Endpoints de status, cancelamento e reprocessamento
- [x] SSE (ou polling) para o front acompanhar progresso
- [x] Idempotência: reenviar o mesmo job não duplica efeitos

### BE-11 · Transcrição: casos de uso e API `[M2][backend][feature][L]`
Cobre RF-10, RF-13, RF-14. Depende de BE-10, WK-03.
- [x] Solicitar transcrição de uma mídia (idioma, nº esperado de falantes opcional)
- [x] Modelos `Transcript`, `Speaker`, `TranscriptSegment` (início, fim, texto, confiança)
- [x] Obter transcrição paginada/por trecho
- [x] Exportar TXT, DOCX, SRT/VTT

### BE-12 · Transcrição: edição de texto e de falantes `[M2][backend][feature][M]`
Cobre RF-11, RF-12, RN-17.
- [x] Editar texto de segmentos, reatribuir falante, renomear falante (propaga em todos os trechos), mesclar falantes
- [x] Versionamento simples das edições e auditoria

### BE-13 · Modelos de documento: CRUD e versionamento `[M3][backend][feature][L]`
Cobre RF-15, RF-16, RN-12.
- [x] Modelo com campos tipados (texto, data, lista, obrigatório, validação) e corpo (DOCX/template)
- [x] Versão imutável por publicação; ativar/desativar
- [x] Modelos padrão do sistema (ata, ofício, memorando, prestação de contas), com seed
- [x] Testes de domínio para versionamento

### BE-14 · Geração de documento por IA (orquestração) `[M3][backend][feature][L]`
Cobre RF-18, RF-19, RF-20, RN-06, RN-08. Depende de BE-13, WK-05.
- [x] Caso de uso: selecionar modelo + transcrições + informações extras, disparar geração assíncrona
- [x] Resultado em campos estruturados: valor, evidência (trecho/timestamp), confiança, status `preenchido`/`pendente`/`ambíguo`
- [x] Documento nasce como Rascunho
- [x] Endpoint para o usuário completar campos pendentes

### BE-15 · Documento: edição, regeneração de seções e versões `[M3][backend][feature][L]`
Cobre RF-21, RF-26, RN-09.
- [x] Edição do conteúdo; regenerar uma seção
- [x] Histórico de versões, diff e restauração
- [x] Aprovado é imutável; edição cria nova versão em Rascunho

### BE-16 · Fluxo de validação e aprovação `[M3][backend][feature][M]`
Cobre RF-24, RF-25, RN-06, RN-07, RN-08, RN-10.
- [x] Máquina de estados: Rascunho → Em validação → Aprovado/Devolvido, com snapshots imutáveis e auditoria
- [x] Administradores e Funcionários ativos validam documentos; autoaprovação é bloqueada por padrão e configurável por instituição
- [x] Devolução exige justificativa
- [x] Bloquear aprovação com campos obrigatórios pendentes ou ambíguos
- [x] Notificações por e-mail aos validadores e ao autor
- [x] Suíte de testes de domínio e API para transições, permissões, campos obrigatórios e notificações

### BE-17 · Revisão automática do documento `[M3][backend][feature][M]`
Cobre RF-22. Depende de WK-06.
- [x] Endpoint que solicita revisão (inconsistências, ortografia, divergências com o modelo) e devolve sugestões acionáveis

### BE-18 · Exportação de documento (DOCX/PDF) `[M3][backend][feature][M]`
Cobre RF-23.
- [x] Renderizar DOCX a partir do modelo e converter para PDF (ex.: LibreOffice headless no worker)
- [x] Armazenar e entregar por URL assinada; registrar na auditoria

### BE-19 · Busca, filtros e dashboard `[M3][backend][feature][M]`
Cobre RF-28, RF-29.
- [x] Busca de documentos/mídias/transcrições (começar com `tsvector` do Postgres): `GET /api/v1/search?q=&types=&page=&page_size=`; `tsvector` em português com prefixo por termo e índices GIN no Postgres (migração `0015_search_index`), `LIKE` no SQLite; regras de acesso do detalhe de cada recurso
- [x] Endpoint de métricas do dashboard: `GET /api/v1/dashboard/summary` (documentos por status, mídias, jobs em andamento, atividade recente); `ADMIN` vê a instituição, demais usuários o próprio escopo
- [ ] Consumo de cotas no resumo do dashboard (depende da BE-20)

Busca: documentos pelo título e seções da versão atual, mídias pelo nome do arquivo (`ILIKE` nos dois bancos) e transcrições pelos trechos e nomes de falantes; mais recentes primeiro, com contagem por tipo. No Postgres há stemming (ex.: "escolar" casa "escola"); no SQLite a busca é por substring e só ignora maiúsculas em ASCII.

### BE-20 · Cotas e consumo `[M4][backend][feature][M]`
Cobre RN-16, RNF-16.
- [x] Registro de uso por instituição (minutos transcritos, GB armazenados, tokens) — lançamentos em `usage_records` (migração `0016_usage_quotas`, com carga inicial das mídias já gravadas); ponto genérico `QuotaService.record_media_stored` para a mídia gerada pela compressão (WK-09/BE-27)
- [x] Bloqueio de novos jobs ao exceder a cota e aviso ao administrador — transcrição, geração/revisão/regeneração por IA e upload respondem `422` `quota-exceeded` (RFC 9457); e-mail aos administradores ativos a 80% e 100%, uma vez por métrica e mês. Cotas padrão por configuração (`DOCFLOW_QUOTA_*`: 600 min/mês, 5 M tokens/mês, 100 GB), sobrescritas por instituição nas colunas `quota_*`
- [x] Rota/tela para alterar a cota de uma instituição — decisão de produto: o `ADMIN` altera as cotas da própria instituição em `PATCH /api/v1/institution` (`quota_transcription_minutes`, `quota_llm_tokens`, `quota_storage_bytes`, nas unidades de `usage`; `null` volta ao padrão; diff em `institution_update`) e no painel "Consumo e cotas" da tela da instituição. Ao alterar, os avisos do mês que o consumo deixou de atingir com o novo limite são liberados para voltar a disparar

### BE-21 · Retenção e direitos do titular (LGPD) `[M4][backend][security][L]`
Cobre RF-30, RF-31, RN-14, RN-15, RNF-07.
- [x] Política de retenção configurável por instituição, executada por rotina agendada — `Institution.retention_days` (padrão 90, entre 7 e 3650, via `PATCH /api/v1/institution`, migração `0018_retention_lgpd`) e tarefa Celery `docflow.tasks.io.purge_expired_media` (fila `io`), que a **WK-11 deve agendar** no Celery Beat (sugestão: diária)
- [x] Exportação e exclusão de dados de um titular — `POST /api/v1/lgpd/data-subject-requests` (`EXPORT`/`DELETE`, ADMIN)
- [x] Habilitação explícita de provedor de IA externo por instituição (RN-15) — trava também na transcrição (API e worker) e no reprocessamento de jobs de IA

> **Decisões (BE-21):**
> - **Retenção:** a expiração é calculada por `Media.created_at + retention_days` (sem coluna `expires_at`), então mudar o prazo vale também para mídias antigas. A rotina remove os objetos sob `<institution_id>/<media_id>/` em `media-raw` e `media-processed` e exclui transcrições, falantes, trechos, histórico de edição, compartilhamentos e sessão de upload; documentos (aprovados ou não) e versões ficam (RN-14) e a auditoria nunca é expurgada. Mídias geradas por compressão (`source_media_id`) expiram pela própria data de criação; ao expirar a original, a cópia só perde o vínculo. O armazenamento liberado volta à cota (BE-20), como na exclusão manual. Cada mídia gera `media.expired`. Se o storage falhar, a mídia fica no banco e volta na próxima execução; processa até 200 mídias por instituição por execução. No PostgreSQL, o trigger append-only de `transcript_edits` passa a aceitar exclusão só quando a transação liga `app.lgpd_purge` (feito apenas pela rotina).
> - **RN-15:** o flag é o `ai_processing_enabled` já existente (o `ai_cloud_enabled` do documento de LGPD). Continua **desligado por padrão** e a migração **não** liga o flag das instituições existentes: ele já era o consentimento exigido para geração/regeneração, e ligá-lo em massa autorizaria envio ao LLM sem decisão do ADMIN. Efeito: instituições que transcreviam sem consentimento passam a receber `403` até o ADMIN habilitar.
> - **Titular:** o titular é um usuário da instituição. A exclusão anonimiza (nome, e-mail não roteável, senha inutilizável, `INACTIVE`, `users.anonymized_at`) em vez de apagar, preservando autoria de documentos aprovados, versões, edições e auditoria (RN-04, Art. 16, I); remove compartilhamentos recebidos. O ADMIN não pode anonimizar a si mesmo nem o último ADMIN ativo (`409`). Participantes de reuniões que não são usuários (falantes, citações em documentos) e o pacote ZIP com mídias ficam fora do escopo.

### BE-22 · Segurança da API `[M4][backend][security][M]`
- [x] Cabeçalhos de segurança, CORS restrito, limite de tamanho de payload, validação rigorosa de entrada
- [x] Revisão do OWASP API Top 10 (principalmente BOLA/IDOR entre tenants)
- [x] `pip-audit` e análise estática (bandit) no CI

### BE-23 · Geração do contrato OpenAPI para o front `[M1][backend][chore][S]`
- [x] Publicar `openapi.json` em `contracts/` a cada mudança; falhar o CI se estiver desatualizado

### BE-24 · Notificações por e-mail `[M1][backend][feature][M]`
- [x] Porta `EmailSender` com adaptador SMTP (`aiosmtplib` e `smtplib`) e `FakeEmailSender` em memória
- [x] Templates HTML e texto puro (convite/boas-vindas, reset de senha, documento para validar, job concluído)
- [x] Testes unitários de renderização e envio com 100% de cobertura


### BE-25 · Transcrição: localizar transcrições de uma mídia `[M2][backend][feature][S]`
Cobre RF-10, RF-14, RF-18. Lacuna encontrada ao testar a transcrição em produção: ao concluir o job, nenhuma rota devolve o `transcript_id` (o job continua apontando para a mídia e não existe listagem). Sem isso, FE-08/FE-09 não abrem a transcrição e FE-12 não consegue listar transcrições para escolher.
- [x] `GET /api/v1/transcripts` paginado, com filtro `media_id`, respeitando o acesso à mídia (autor, administradores e compartilhados); também aceita `search` (nome do arquivo) e `sort_by`/`sort_order`, e cada item traz `media_filename`, `speakers_count` e `segments_count`
- [x] Detalhe/listagem de mídia indicam a transcrição mais recente (`latest_transcript_id`, `null` sem transcrição)
- [x] Contrato e cliente TypeScript atualizados; testes de API, inclusive isolamento entre instituições e funcionário sem compartilhamento
- [x] Sem migração: usa `transcripts.created_at`/`media_id` existentes; o job de transcrição continua apontando para a mídia (`resource_type` `MEDIA`)

### BE-26 · Instituição: consultar e editar dados cadastrais `[M1][backend][feature][S]`
Cobre RF-01. O contrato prevê `GET /api/v1/institution` e `PATCH /api/v1/institution`, mas a API não implementa; hoje a tela "Dados institucionais" só salva no `mock-api`.
- [x] `GET` para qualquer usuário da instituição e `PATCH` restrito ao administrador (nome, e-mail, telefone, endereço; CNPJ imutável)
- [x] Auditoria da alteração; contrato e cliente TypeScript atualizados
- [x] `GET /institution` também devolve `ai_processing_enabled` e `allow_author_self_approval` (o consentimento de IA não tinha leitura pela API); `PATCH` rejeita com `422` qualquer campo fora de nome/e-mail/telefone/endereço (inclusive `cnpj` e `institution_type`); telefone/endereço vazios limpam o valor; auditoria `institution_update` com o diff
- [x] Uso/cotas no `GET /institution` (campo `usage`, BE-20)
- [x] Política de retenção citada no contrato para `GET /institution` (`retention_days`, entregue na BE-21)

### BE-27 · Compressão: endpoint de solicitação `[M4][backend][feature][S]`
Cobre RF-08, RN-18. Depende de WK-09. O contrato prevê `POST /api/v1/media/{media_id}/compress`, mas a rota não existe; a WK-09 cobre só o worker.
- [x] Enfileirar o job com perfil (`LIGHT`, `HIGH_QUALITY`, `AUDIO_ONLY`), com idempotência (`Idempotency-Key`; sem ela, mesma mídia + mesmo perfil devolve o job ativo/concluído), exigindo acesso à mídia (`can_access_media`), devolvendo `202` com o `Job`; `409` para mídia fora de `READY`, `422` para perfil incompatível
- [x] Ao concluir, o job aponta para a nova mídia gerada (original nunca sobrescrito); tamanhos antes/depois disponíveis — campo `compression` do `Job` (`profile`, `original_size_bytes`, `output_media_id`, `output_filename`, `output_size_bytes`); o job continua com `resource_id` = mídia original, então `GET /jobs?media_id=` não muda; `source_media_id` na resposta de mídia
- [x] Reprocessar/retentar um job de compressão volta para a fila `cpu`; `POST /jobs` com `VIDEO_COMPRESSION` retorna `422` (o perfil só é informado pela rota da mídia)

### BE-28 · Mídia: sessões de upload persistentes `[M1][backend][feature][S]`
Cobre RF-05, RNF-03. As sessões de upload multipart ficam num dicionário em memória do processo da API: um deploy ou reinício no meio do envio perde a sessão e a retomada da FE-06 deixa de funcionar; também impede mais de uma réplica.
- [x] Persistir `upload_id`, partes e expiração no Postgres (ou Redis) — tabela `media_upload_sessions` (migração `0012_media_upload_sessions`), expiração de 24 h e `MediaUploadService.cleanup_expired_sessions()` para o job agendado da WK-11
- [x] Retomada após reinício da API coberta por teste

### BE-29 · Auditoria: eventos de autenticação e mídia `[M1][backend][feature][S]`
Cobre RF-27, RN-11. Lacuna da BE-07 encontrada na FE-22: `AuditAction.LOGIN`, `LOGOUT`, `UPLOAD` e `DELETE` existem, mas nenhum caso de uso grava esses eventos, e a categoria "Autenticação" da tela de auditoria fica vazia.
- [x] Gravar login (sucesso e falha, sem dados sensíveis), logout, upload concluído e exclusão de mídia, com usuário, IP e recurso
- [x] Padronizar `action`/`resource_type` com os eventos já gravados (`document.*`, `transcript.*`, `institution.*`) e atualizar o mapeamento da tela de auditoria (FE-22)
- [x] Testes de API garantindo o evento de cada caso de uso

Eventos gravados: `auth.login_succeeded`, `auth.login_failed` (`details.reason`: `invalid_credentials` ou `inactive_user`) e `auth.logged_out` com `resource_type=auth` e `resource_id` = usuário; `media.uploaded` (no `complete`) e `media.deleted` com `resource_type=media` e `resource_id` = mídia. Nenhum guarda senha, e-mail ou token. Login com e-mail não cadastrado não grava evento: sem usuário não há instituição (tenant) a quem atribuir, e gravar na trilha de outra instituição vazaria a tentativa; fica só no log da aplicação, sem o e-mail. Os valores legados `login`, `logout`, `upload` e `delete` continuam no enum (e com rótulo na tela) para registros antigos, mas não são mais gravados nem aparecem no filtro por ação. Tentativas bloqueadas pelo *rate limit* (429) não geram evento, para o ataque não inflar a trilha.
---

# 🔧 WORKERS (processamento assíncrono e IA)
- [x] `media.size_bytes` como `BIGINT` (migração `0013`): era `INTEGER` e estourava acima de ~2,1 GB no Postgres, abaixo do limite de 10 GB

### WK-01 · Infraestrutura de workers (Celery + Redis) `[M1][workers][chore][M]`
- [x] Celery configurado no mesmo código-base do backend (`docflow.core.celery` e `docflow.worker`), com 3 filas separadas: `io`, `cpu`, `ai`
- [x] Retentativas com backoff exponencial, `acks_late=True`, `task_reject_on_worker_lost=True`, `visibility_timeout=14400s`
- [x] Entrypoint CLI padronizado (`celery -A docflow.worker worker -Q io`) e task de healthcheck `ping_worker`
- [x] Testes unitários cobrindo filas, rotas, retentativas e configurações com Redis

### WK-02 · Extração de metadados e validação de mídia `[M1][workers][feature][M]`
Cobre RF-06, RN-05.
- [x] `ffprobe`: duração (validar limite máximo de 2h30), codecs, resolução, áudio presente
- [x] Rejeitar arquivo corrompido, sem áudio ou acima de 2h30 com mensagem clara

### WK-03 · Interface `TranscriptionProvider` + primeiro adaptador `[M2][workers][feature][L]`
Cobre RF-10, RF-11. Depende de DOC-06.
- [x] Interface (Protocol) e **fake** determinístico para testes
- [x] Adaptador do provedor escolhido com diarização, tratamento de limites, erros e *rate limit*
- [x] Mapeamento para o modelo interno (segmentos, falantes, confiança)
- [x] Testes de contrato do adaptador

### WK-04 · Pipeline de transcrição `[M2][workers][feature][L]`
Cobre RF-09, RF-10, RNF-01. Depende de WK-02, WK-03.
- [x] Extrair/normalizar o áudio com FFmpeg (mono, 16 kHz) **sem baixar 10 GB para memória** (streaming/disco temporário com limpeza)
- [x] Enviar áudio (não o vídeo) ao provedor; acompanhar por webhook ou *polling*
- [x] Persistir resultado; atualizar progresso; limpar arquivos temporários
- [x] Cancelamento, retentativa e tratamento de arquivos longos (chunking se o provedor exigir)

### WK-05 · Interface `LLMProvider` + saída estruturada `[M3][workers][feature][L]`
Cobre RNF-12. Depende de DOC-06.
- [x] Interface com **fake** e adaptador do provedor escolhido
- [x] Saída estruturada validada por Pydantic (reparo/retentativa em caso de saída inválida)
- [x] Controle de custo (contagem de tokens) e *timeouts*

### WK-06 · Agente de geração de documentos `[M3][workers][feature][L]`
Cobre RF-18, RF-19, RF-20, RN-08. Depende de WK-05.
- [x] Prompts versionados por tipo de documento (ata, ofício, prestação de contas)
- [x] Extração de participantes, pauta, decisões, responsáveis, prazos e encaminhamentos
- [x] Cada campo com evidência (timestamps/trechos); **sem evidência → `pendente`**, nunca valor inventado
- [x] Transcrições longas: segmentação (map-reduce) respeitando o contexto do modelo
- [x] Proteção contra *prompt injection* vindo da transcrição (conteúdo tratado como dado)

### WK-07 · Agente de revisão `[M3][workers][feature][M]`
Cobre RF-22. Verifica inconsistências, ortografia e aderência ao modelo, devolvendo sugestões estruturadas.
- [x] Modelos de domínio (`DocumentReviewFinding`, `DocumentReviewOutput`) e verificações determinísticas de aderência ao modelo (`detect_template_divergences`: campos obrigatórios pendentes, ambiguidade, datas ISO e `min_items`) em `docflow.domain.document_review`
- [x] Agente dedicado `docflow.tasks.document_review_agent` com prompts versionados por categoria (`wk07-ata-v1`, `wk07-oficio-v1`, `wk07-prestacao-contas-v1`, `wk07-general-v1`), defesa contra *prompt injection* e fusão deduplicada com checagens determinísticas, integrado à rota `POST /api/v1/documents/{id}/review` (`BE-17`)
- [x] Testes unitários em `tests/test_document_review_agent.py`

### WK-08 · Suíte de avaliação da IA (evals) `[M3][workers][test][L]`
Cobre RNF-12. Depende de DOC-14.
- [x] Conjunto de referência (transcrições + documentos esperados, anonimizados) — casos de documentos em `docs/modelos-documentos/evals/` e transcrições (WER/DER) em `docs/modelos-documentos/evals/transcriptions/`, validados com `anonymized=true` e `validate_fields_schema`
- [x] Métricas: WER e DER para transcrição (`compute_wer`, `compute_der`); precisão/recall/F1 dos campos, taxa de alucinação (`RN-08`), fidelidade de evidências (`RF-20`), acurácia de status (`RF-19`) e resistência a *prompt injection* (`WK-06`) para documentos em `docflow.domain.evals`
- [x] Execução manual/agendada (não bloqueia o CI normal) com relatório comparável entre versões de prompt/modelo — CLI `docflow-evals` (`run` e `compare` em JSON/Markdown) e workflow `.github/workflows/ai-evals.yml` (`workflow_dispatch` + `schedule`)

### WK-09 · Worker de compressão de vídeo `[M4][workers][feature][L]`
Cobre RF-08, RN-18.
- [x] Perfis predefinidos com FFmpeg: `LIGHT` (H.264 até 720p, CRF 28, AAC 96k → `-leve.mp4`), `HIGH_QUALITY` (H.264 até 1080p, CRF 22, AAC 160k → `-alta-qualidade.mp4`) e `AUDIO_ONLY` (AAC 128k → `-somente-audio.m4a`); nunca amplia a resolução
- [x] Progresso por parse de `-progress pipe:1` (`out_time_us`) sobre a duração da mídia; leitura do original por URL assinada interna e saída em diretório temporário removido ao fim; saída enviada como NOVA mídia (`READY`, `source_media_id` = original, prefixo próprio no storage, multipart acima de 50 MB) — o original nunca é sobrescrito (RN-18)
- [x] Tamanho antes/depois em `jobs.result` (migração `0014_media_compression`, que também cria `media.source_media_id`); limites: `COMPRESSION_TIMEOUT_SECONDS` (padrão 4 h, sem retentativa ao estourar), `soft_time_limit` do Celery com margem e `COMPRESSION_THREADS` (padrão 2); task `docflow.tasks.cpu.compress_video` na fila `cpu` (container `docflow-worker-cpu`); cancelamento interrompe o FFmpeg e descarta saída parcial; auditoria `media.compressed`; a nova mídia entra na cota de armazenamento (`QuotaService.record_media_stored`, BE-20) — a compressão em si não tem cota (RN-16)
- [x] Testes com vídeos pequenos gerados pelo ffmpeg em tempo de teste (os três perfis), cancelamento, tempo limite e upload multipart

### WK-10 · Worker de exportação (DOCX/PDF) `[M3][workers][feature][M]`
Cobre RF-23. Preenche o modelo DOCX, converte para PDF e salva no storage.
- [x] Task dedicada `docflow.tasks.cpu.export_document` na fila `cpu` com `soft_time_limit`/`time_limit` e roteamento automático (inclusive em reprocessamentos via `job_task_name`)
- [x] Renderização de modelos DOCX (parágrafos, *runs* divididos, tabelas, cabeçalho e rodapé), HTML/Jinja2 com escape automático e fallback HTML, além de conversão via LibreOffice headless (`libreoffice_binary` e `libreoffice_timeout_seconds` configuráveis em `Settings`)
- [x] Upload para o bucket `documents` com cancelamento seguro, auditoria `document.exported`, retentativas em falhas transitórias e suíte de testes unitários/worker em `tests/test_document_export.py`

### WK-11 · Tarefas agendadas `[M4][workers][feature][M]`
- [x] Celery Beat (`CELERY_BEAT_SCHEDULE` na fila `io` em `docflow.core.celery`): retenção/expiração diária (`docflow.tasks.io.purge_expired_media`, `BE-21`), limpeza horária de uploads abandonados (`docflow.tasks.io.cleanup_abandoned_uploads`, `BE-28`), limpeza diária de temporários órfãos (`docflow.tasks.io.cleanup_temp_files`) e consolidação diária de uso de armazenamento (`docflow.tasks.io.consolidate_usage`, `BE-20`)
- [x] Implementação das rotinas em `docflow.tasks.scheduled` e testes em `tests/test_scheduled_tasks.py`

---

# 🎨 FRONTEND (React / TypeScript)

### FE-01 · Preparar o frontend para integração `[M0][frontend][chore][M]`
- [x] Migrar protótipo para `apps/web`; dividir `App.tsx` (692 linhas) em módulos por funcionalidade (`auth`, `media`, `transcripts`, `templates`, `documents`, `admin`)
- [x] React Router, TanStack Query, cliente HTTP, tratamento global de erro
- [x] Remover `localStorage` como fonte de dados e **nunca armazenar senhas**
- [x] Variáveis via `VITE_*` (somente públicas) — segredos jamais no front
- [x] ESLint/oxlint, Prettier/oxfmt, Vitest e Testing Library

### FE-02 · Design system e acessibilidade `[M1][frontend][feature][M]`
Cobre RNF-10, RNF-11.
- [x] Componentes base (botão, formulário, tabela, modal, toast, upload)
- [x] Contraste, foco por teclado, rótulos ARIA, navegação por leitor de tela (WCAG 2.1 AA)
- [x] Layout responsivo

### FE-03 · Cliente de API tipado `[M1][frontend][chore][S]`
Depende de BE-23. Gerar cliente TS a partir do OpenAPI (`orval`/`openapi-typescript`) e automatizar no CI.
- [x] Gerador determinístico de esquema e tipos OpenAPI 3.1 (`apps/web/scripts/generate-openapi-client.mjs` → `apps/web/src/lib/api-schema.gen.ts`)
- [x] Cliente HTTP tipado (`apps/web/src/lib/api-client.ts`) integrado ao tratamento RFC 9457 (`http-client.ts`)
- [x] Verificação automatizada de sincronia do contrato no CI (`generate:api:check` em `.github/workflows/web-quality.yml`)

### FE-04 · Cadastro de instituição, login e recuperação de senha `[M1][frontend][feature][M]`
Cobre RF-01, RF-02. Depende de BE-04, BE-05.
- [x] Fluxos de cadastro, login, esqueci/redefinir senha
- [x] Renovação de sessão e redirecionamento ao expirar
- [x] Rotas protegidas por perfil

### FE-05 · Gestão de usuários (administrador) `[M1][frontend][feature][M]`
Cobre RF-03. Depende de BE-06.
- [x] Listagem da equipe com indicadores, busca por nome/e-mail e filtros por perfil e status (`BE-06`)
- [x] Criação, edição de perfil/dados e ativação/inativação com proteção do último Administrador ativo (`RN-02`) e preservação de autoria (`RN-04`)

### FE-06 · Upload de mídia (até 10 GB) `[M1][frontend][feature][L]`
Cobre RF-05, RN-05. Depende de BE-08.
- [x] Upload multipart por partes, com paralelismo limitado, **retomada** após queda e botão de cancelar
- [x] Barra de progresso, velocidade e tempo restante
- [x] Validação do limite de 10 GB e dos formatos antes de enviar
- [x] Testar com arquivo grande e com perda de conexão

### FE-07 · Biblioteca de mídias `[M1][frontend][feature][M]`
Cobre RF-07, RF-09. Lista, filtros, status do processamento em tempo real (SSE/polling), pré-visualização, download e exclusão.
- [x] Listagem e filtros por busca textual, formato (`Vídeo`/`Áudio`) e status de processamento
- [x] Acompanhamento de status e progresso em tempo real (SSE/polling), cancelamento e reprocessamento de jobs (`RF-09`)
- [x] Pré-visualização em modal com player nativo (`<video>`/`<audio>`), download via URL pré-assinada e exclusão com confirmação (`RF-07`, `RN-14`)

### FE-08 · Solicitar e acompanhar transcrição `[M2][frontend][feature][M]`
Cobre RF-09, RF-10. Depende de BE-11.
- [x] Solicitação de transcrição em `pt-BR` com diarização (`RN-05`, `RN-15`, `RN-17`) via modal dedicado e atalho rápido na biblioteca de mídias
- [x] Acompanhamento de fila e progresso em tempo real (`SSE/Polling`), notificação ao concluir e ações de cancelar/reprocessar (`RF-09`)

### FE-09 · Editor de transcrição com player sincronizado `[M2][frontend][feature][L]`
Cobre RF-11, RF-12, RF-14. Depende de BE-12.
- [x] Clique no trecho leva ao instante no vídeo; destaque do trecho atual
- [x] Edição de texto e troca de falante; renomear falantes com propagação
- [x] Marcar trechos de baixa confiança
- [x] Virtualização da lista para transcrições longas
- [x] Exportação (TXT/DOCX/SRT)

### FE-10 · Compressão de vídeo `[M4][frontend][feature][M]`
Cobre RF-08, RN-18. Seleção de perfil, progresso, comparativo antes/depois e download.
- [x] Modal de seleção de perfil (`Reunião – leve`, `Alta qualidade`, `Somente áudio`) com estimativa antes/depois e garantia não destrutiva (`RN-18`)
- [x] Painel de acompanhamento em tempo real com progresso, cancelar/reprocessar, comparativo antes/depois (`%` e economia) e download do novo arquivo gerado

### FE-11 · Biblioteca de modelos `[M3][frontend][feature][L]`
Cobre RF-15, RF-16. Depende de BE-13.
- [x] Lista, criação/edição de modelos e campos, versões e ativação
- [x] Pré-visualização do modelo

### FE-12 · Assistente de geração de documento `[M3][frontend][feature][L]`
Cobre RF-18, RF-19, RF-20. Depende de BE-14.
- [x] Passos: escolher modelo → escolher transcrição(ões) → informações extras → gerar
- [x] Tela de revisão de campos com valor, evidência clicável (leva ao trecho da transcrição) e confiança
- [x] Destaque dos campos pendentes/ambíguos e formulário para completar

### FE-13 · Editor de documento, versões e revisão automática `[M3][frontend][feature][L]`
Cobre RF-21, RF-22, RF-26. Depende de BE-15, BE-17.
- [x] Edição, regeneração de seção, sugestões da revisão automática aplicáveis com um clique
- [x] Histórico de versões com comparação e restauração

### FE-14 · Fluxo de validação e exportação `[M3][frontend][feature][M]`
Cobre RF-23, RF-24, RF-25. Depende de BE-16, BE-18.
- [x] Enviar para validação, aprovar, devolver com justificativa (validação por usuário ativo; autoaprovação segue a política institucional)
- [x] Mensagens claras de bloqueio (campos obrigatórios pendentes)
- [x] Exportar DOCX/PDF

### FE-15 · Dashboard, busca e auditoria `[M3][frontend][feature][M]`
Cobre RF-27, RF-28, RF-29. Dashboard real, busca/filtros globais e tela de auditoria do administrador.
- [x] Dashboard institucional real com contagem de documentos por status (`Rascunho`, `Em validação`, `Aprovado`, `Devolvido`), mídias em processamento e atividades recentes (`RF-28`)
- [x] Busca global (`Ctrl+K`) entre documentos, mídias e transcrições e filtros locais em cada módulo (`RF-29`)
- [x] Tela de auditoria exclusiva do administrador da instituição com filtros por busca, usuário, categoria e período, paginação e aviso de imutabilidade (`RF-27`, `RN-03`, `RN-11`)

### FE-16 · Configurações da instituição, cotas e privacidade `[M4][frontend][feature][M]`
Cobre RF-30, RN-14, RN-15, RN-16. Retenção, provedores de IA habilitados, consumo e solicitações de titulares.
- [x] Consumo e cotas da instituição configuráveis pelo administrador (`RN-16`) e consentimento de processamento por IA em nuvem (`RN-15`)
- [x] Configuração do prazo de retenção de mídias e transcrições (`7–3650` dias, `RN-14`) via `PATCH /api/v1/institution`
- [x] Painel de solicitações de titulares LGPD (`EXPORT` com download JSON e `DELETE` com confirmação explícita e comprovante de anonimização) via `POST /api/v1/lgpd/data-subject-requests` (`RF-30`)

### FE-17 · Testes end-to-end `[M4][frontend][test][M]`
Playwright cobrindo o fluxo principal: cadastro → upload → transcrição → geração → validação → exportação (usando provedores fake).
- [x] Configuração Playwright (`apps/web/playwright.config.ts`) e scripts `test:e2e` / `test:e2e:ui` em `apps/web/package.json`
- [x] Suíte E2E (`apps/web/e2e/main-flow.spec.ts`) com provedores fake (`apps/web/e2e/fake-api-server.ts`) cobrindo cadastro → upload → transcrição → geração → validação → exportação
- [x] Workflow de execução E2E dedicado em `.github/workflows/web-e2e.yml`

### FE-18 · Integração do front com a API real `[M1][frontend][feature][L]`
Cobre RF-01, RF-02, RF-04, RF-05, RF-06, RNF-05. Depende de FE-03, BE-04, BE-05, BE-08.
As telas de FE-04, FE-06 e FE-07 foram entregues sobre `mock-api`. Recorte desta issue: autenticação, sessão e biblioteca de mídias passam a usar a API; os demais módulos continuam no `mock-api` até as suas issues. Issues de front abertas a partir daqui devem nascer integradas. Decisão: refresh token em memória + `sessionStorage` (sobrevive ao F5, some ao fechar a aba; sem mudança de contrato nem CORS com credenciais).

**Front**
- [x] Corrigir `VITE_API_BASE_URL` para ser só a origem (`http://localhost:8000`); valores antigos terminados em `/api/v1` são normalizados para não gerar `/api/v1/api/v1/...`
- [x] Autenticação real via API: cadastro (instituição + administrador), login, refresh, logout, esqueci/redefinir senha; access token só em memória; renovação automática em `401` com uma única renovação compartilhada entre requisições simultâneas
- [x] Refresh token em memória + `sessionStorage`; logout limpa a aba antes de revogar na API
- [x] Sessão e perfil a partir de `GET /api/v1/auth/me` (retomada após F5); rotas protegidas usando o perfil devolvido pela API
- [x] Link do e-mail (`/reset-password?token=`) abre a tela de redefinição com o código preenchido
- [x] Mídia (FE-06/FE-07) pela API: upload multipart direto no Silo, listagem, pré-visualização e download por URL assinada, exclusão; acompanhamento do processamento por polling da listagem
- [x] Upload declara a duração real lida no navegador e falha com mensagem clara se o bucket não expuser o `ETag`
- [x] Erros exibidos ao usuário com `request_id` (RFC 9457 e também o formato `{"detail"}`/422 do FastAPI)
- [x] `mock-api` restrito a testes e demonstração local (`VITE_DATA_SOURCE=mock`); o build de produção sempre usa a API
- [x] Regras do formulário alinhadas à API: senha com no mínimo 8 caracteres e CNPJ obrigatório
- [x] Teste de fumaça contra a stack local (Playwright, executado manualmente): cadastro → login → upload → validação pelo worker → pré-visualização → F5 → logout → recuperação de senha pelo Mailpit → download → exclusão. Automação fica na FE-17

**Backend (necessário para a integração funcionar fora dos testes)**
- [x] CORS na API com origens explícitas (`CORS_ALLOWED_ORIGINS` ou `DOCFLOW_CORS_ALLOWED_ORIGINS`), expondo `X-Request-ID`, `Retry-After` e `Content-Disposition`
- [x] Aceitar os nomes de variável do `.env` da raiz e do Terraform sem prefixo (`DATABASE_URL`, `CORS_ALLOWED_ORIGINS`, `S3_*`, `WEB_BASE_URL`); antes eram ignorados e a API caía em SQLite e storage em memória
- [x] Login retornava 500 fora dos testes (`lru_cache` recebendo `Settings`, que não é hashable)
- [x] Erros não tratados viram `500` RFC 9457 com `request_id`, também com cabeçalhos CORS
- [x] Links de e-mail (convite e recuperação) absolutos via `WEB_BASE_URL`
- [x] URLs assinadas usando `S3_PUBLIC_ENDPOINT` (o navegador não alcança `http://silo:9000`); download como anexo (`Content-Disposition`); assinatura SigV4 com codificação RFC 3986
- [x] `created_at` na resposta de mídia (contrato atualizado)
- [x] Dependências: `psycopg` declarado; `redis` ≥ 6.1 e `packaging` (o worker não subia com o Celery/kombu do lock)
- [x] Alembic usa a mesma `DATABASE_URL` da aplicação; migração `0006` com `CHECK` portável (falhava no Postgres)

**Ambiente local e deploy**
- [x] `docker-compose.dev.yml`: setup do Silo chamava `mcli` (o binário da imagem é `mc`) e reportava sucesso mesmo falhando — buckets e usuário da aplicação não eram criados
- [x] `make api-migrate`, `make api-dev` e `make worker-dev` usando o `.env` da raiz; `make test` usa Poetry
- [x] CORS no bucket do Silo para `PUT`/`GET` por URL assinada, expondo `ETag` (dev e prod usam `MINIO_API_CORS_ALLOW_ORIGIN`; restringir à origem do web é melhoria opcional)
- [x] `apps/server/Dockerfile` (não existia; o workflow `deploy-server` falhava em todo push), com ffmpeg/ffprobe e migração antes de subir a API
- [x] `infra/apps`: comandos dos containers apontando para `docflow.main`/`docflow.worker` (antes `app.*`), migração antes da API e `WEB_BASE_URL`
- [x] Build do web recebe `VITE_API_BASE_URL` (build-arg no Dockerfile e no workflow `deploy-web`)
- [x] Conferir no Infisical (`/apps/cors_allowed_origins` com `https://docflow.gabrieldevops.dev.br`; `/databases/silo_public_endpoint` com `https://docflow-s3.gabrieldevops.dev.br`) e acompanhar o primeiro deploy do servidor
- [x] Porta `8000` do servidor liberada: o Portainer a publicava (túnel Edge, não usado) e a API não subia
- [x] Usuário e senha codificados (`urlencode`) em `DATABASE_URL` e `REDIS_URL` no Terraform; senha com `@` quebrava a URL
- [x] Alembic escapa o `%` da `DATABASE_URL` (o `ConfigParser` falhava com a senha codificada)
- [x] Postgres e Redis com `restart = "unless-stopped"`: não voltavam sozinhos após reboot da VM e derrubavam API e workers

Fora do recorte: telas de transcrição (FE-19), compressão (FE-23, BE-27), usuários e instituição (FE-20, BE-26), modelos (FE-21) e auditoria/dashboard/busca (FE-22) continuam no `mock-api` até as suas issues de integração. Limitações encontradas: o título digitado no upload não é persistido (a API não tem campo de título); cancelar/reprocessar mídia não tem endpoint; as sessões de upload ficam em memória no processo da API (retomada se perde ao reiniciar e não funciona com mais de uma réplica) — BE-28; SSE de jobs exige outra forma de autenticação, pois `EventSource` não envia `Authorization`.


### FE-19 · Integração da transcrição com a API `[M2][frontend][feature][L]`
Cobre RF-09 a RF-14. Depende de BE-11, BE-12, BE-25. As telas da FE-08 e FE-09 foram entregues sobre `mock-api`; em modo API a solicitação de transcrição está oculta.
- [x] Solicitar transcrição (`POST /media/{id}/transcribe`, com `Idempotency-Key`) com idioma e nº de falantes; acompanhar o job por polling (`GET /jobs/{id}`), com cancelar/reprocessar
- [x] Lista de transcrições e abertura no editor a partir da mídia (BE-25): ação "Abrir transcrição" na biblioteca e no job concluído; mídia com transcrição aparece como "Transcrito"
- [x] Editor: trechos paginados ("Carregar mais trechos"), edição de texto, troca/renomeação/mesclagem de falantes e histórico de edições pela API
- [x] Player sincronizado usando a URL assinada de pré-visualização da mídia
- [x] Exportação TXT/DOCX/SRT/VTT por `GET /transcripts/{id}/export` (requisição autenticada + download por blob)
- [x] Testes vitest com `fetch` simulado (solicitação, polling, cancelar/reprocessar, editor, histórico e exportação); modo `mock` inalterado
- [ ] Teste de fumaça contra a stack local com provedor de transcrição `fake`

Limitações encontradas: o `Job` não expõe o idioma/nº de falantes solicitados nem quem solicitou (a fila mostra o idioma da transcrição quando concluída). Corrigido depois da entrega: os endpoints de detalhe/edição/exportação de transcrição (`/transcripts/{id}/...`) só verificavam a instituição; agora exigem acesso à mídia (autor, administradores e compartilhados), como a listagem da BE-25.

### FE-20 · Integração de usuários e instituição com a API `[M1][frontend][feature][M]`
Cobre RF-01, RF-03, RN-02, RN-07, RN-15. Depende de BE-06, BE-26. As telas da FE-05 e "Dados institucionais" foram entregues sobre `mock-api`.
- [x] Equipe: listar, convidar, editar perfil e ativar/inativar por `GET/POST/PATCH /users`, com as mensagens de bloqueio do último administrador
- [x] Dados da instituição por `GET/PATCH /institution` (BE-26)
- [x] Política de autoaprovação (`/institutions/document-approval-policy`) e consentimento de IA (`/institutions/ai-processing-consent`) configuráveis pelo administrador
- [x] Em modo API: novo usuário recebe convite por e-mail (sem senha no formulário), e-mail não editável, CNPJ e tipo bloqueados; após salvar, a instituição da sessão é atualizada; erros do backend exibidos com `request_id`. Modo `mock` inalterado

### FE-21 · Integração da biblioteca de modelos com a API `[M3][frontend][feature][M]`
Cobre RF-15, RF-16, RN-12. Depende de BE-13. As telas da FE-11 foram entregues sobre `mock-api`.
- [x] Listar, criar, editar, ativar/desativar e excluir modelos por `/templates` (excluir = `DELETE`, que na API é a desativação lógica; reativar por `PATCH is_active`)
- [x] Publicar versões e consultar o histórico por `/templates/{id}/versions`; modelos padrão do sistema só leitura
- [x] Edição: metadados por `PATCH` e nova versão só quando os campos mudam; chaves de campos já publicados ficam estáveis e passam a seguir a regra da API (snake_case, começando por letra, sem palavras do Jinja, sem duplicatas)
- [x] Corpo da versão: o formulário não edita o corpo; na criação é gerado HTML/Jinja a partir dos campos; nas novas versões o DOCX é mantido e o HTML é mantido se as chaves não mudaram (senão é regerado)
- [x] Categorias da API mapeadas (`ATA`, `OFICIO`, `MEMORANDO`, `PRESTACAO_CONTAS`); "Memorando" e categorias livres passam a aparecer no filtro e no formulário

Limitações: a API só tem campos texto, data e lista, então em modo API o formulário não oferece "Número" e "Moeda" (no mock continuam); a API não guarda nota de versão (campo oculto em modo API); regras de validação dos campos (`min_items`...) são preservadas, mas não editáveis na tela; a contagem de campos no card só aparece no mock, pois a listagem da API não traz os campos (o histórico é buscado ao abrir a pré-visualização ou a edição).

### FE-22 · Integração da auditoria, dashboard e busca com a API `[M3][frontend][feature][M]`
Cobre RF-27, RF-28, RF-29. Depende de BE-07, BE-19. As telas da FE-15 foram entregues sobre `mock-api`.
- [x] Auditoria do administrador por `GET /audit` com filtros e paginação do servidor
- [x] Dashboard pelo endpoint de métricas (depende de BE-19)
- [x] Busca global pelo endpoint de busca (depende de BE-19)

Auditoria: filtros por usuário (`user_id`), categoria (`resource_type`, agrupado pelas categorias da tela), ação (`action`) e período (`start_date`), todos no servidor. A API não tem busca textual: em modo API a busca livre foi substituída pelo filtro por ação. Desde a BE-29 a categoria "Autenticação" filtra por `resource_type=auth` e "Mídia" inclui `media`; a exportação (BE-18) aparece como `document.export_requested`/`document.exported`.

Dashboard e busca: em modo API, `ApiDashboardPage` usa `GET /dashboard/summary` (status dos documentos, processamentos em andamento com nome do recurso e progresso, atividade recente; funcionário vê só a própria atividade) e `ApiGlobalSearchModal` usa `GET /search` com espera de 250 ms após a digitação, contagem por categoria e até 20 resultados. A lista de documentos recentes do painel não aparece em modo API até a integração de documentos; os resultados navegam para a tela do módulo, sem abrir o item específico.

### FE-23 · Integração da compressão de vídeo com a API `[M4][frontend][feature][S]`
Cobre RF-08, RN-18. Depende de WK-09, BE-27. As telas da FE-10 foram entregues sobre `mock-api`; em modo API a compressão está oculta.
- [x] Solicitar compressão por perfil (`POST /media/{id}/compress` com `Idempotency-Key`) e acompanhar o job por polling (`GET /jobs/{id}`; a lista inicial vem de `GET /jobs?job_type=VIDEO_COMPRESSION`), com cancelar/reprocessar (`/jobs/{id}/cancel` e `/reprocess`); erros da API pelo tratamento global (`ApiProblemError`)
- [x] Comparativo antes/depois (campo `compression` do `Job`) e download da nova mídia pela API (URL assinada de `GET /media/{output_media_id}`); ao concluir, a biblioteca é recarregada e a nova mídia aparece nela
- [x] Modo `mock` inalterado; o botão "Comprimir vídeo" do cabeçalho só aparece quando a compressão está disponível

Limitações: o job não expõe o solicitante (a coluna fica sem autor); a tela não sabe o codec da mídia, então um "vídeo" sem faixa de vídeo só é recusado pela API (`422`, exibido com `request_id`).
---

# Resumo

| Área | Issues | Marcos principais |
|---|---|---|
| Documentação | 16 | ADRs e modelo de domínio em M0 |
| Infraestrutura | 21 | HCP Terraform, Infisical e servidor em M0–M1 |
| Backend | 29 | Auth e upload em M1, documentos em M3 |
| Workers | 11 | Transcrição em M2, IA de documentos em M3 |
| Frontend | 23 | Upload e auth em M1, editor em M2–M3 |
| **Total** | **100** | |

## Caminho crítico recomendado (primeiras duas semanas)
1. **Todos:** DOC-01, DOC-06 (spike do provedor de IA — destrava workers), DOC-08, DOC-10.
2. **C (infra):** INF-01 → INF-02 → INF-03/04 → INF-05 → INF-19 (agent) → INF-06 → INF-20 → INF-08 → INF-09.
3. **A (back/workers):** BE-01, BE-02, BE-03 → BE-04/05 → WK-01.
4. **B (front):** FE-01, FE-02, FE-03 → FE-04.

> [!TIP]
> Entregue uma **fatia vertical mínima o quanto antes**: upload → transcrição com falantes → ata gerada → exportação, mesmo com UI simples. Compressão, cotas e observabilidade completas podem esperar.
