# Runbook de Operação em Produção — DocFlow (`docs/runbook-operacao.md`)

Este runbook reúne os procedimentos operacionais padronizados para operar o **DocFlow** em produção no servidor **on-premise**: **deploy**, **rollback**, **rotação de segredos**, **backup e restore** (PostgreSQL, Silo S3 e recuperação de desastre) e **resposta a incidentes comuns**.

Ele atende à issue **`DOC-15`** em conjunto com o [Guia de Desenvolvimento Local](./guia-desenvolvimento-local.md) e complementa a documentação técnica de infraestrutura em [`infra/README.md`](../infra/README.md).

> [!CAUTION]
> **Regra de ouro de operação:**
> - **Nunca** altere contêineres manualmente com `docker run` fora do Terraform, salvo contenção emergencial temporária — reconcilie sempre via `infra/` + HCP Terraform Cloud.
> - **Nunca** salve senhas, tokens, `.env` ou `terraform.tfvars` no Git. Todos os segredos de produção residem exclusivamente no **Infisical (`env_slug = "prod"`)**.

---

## 1. Mapa Rápido do Ambiente de Produção

| Componente | Detalhe Operacional | Referência |
| :--- | :--- | :--- |
| **Servidor On-Premise** | `VM1-ubuntu-2204-cloud-init` (Ubuntu 22.04.5 LTS, 4 vCPUs Intel i3-12100T, **7.8 GiB RAM**, **99 GB** disco `/dev/sda1`, Docker 29.9.3) | [`infra/docs/servidor.md`](../infra/docs/servidor.md) |
| **Acesso Privado (VPN)** | **Tailscale (`100.102.165.104`)** — SSH (`:22`, somente chave), Grafana (`:3000`), Prometheus (`:9091`), pgAdmin (`:5050`), Portainer (`:9443`), SonarQube (`:9000`/config.), Hub de documentação MkDocs (`:8090`), Silo Console (`:9001`) | [`infra/AGENTS.md`](../infra/AGENTS.md) |
| **Exposição Pública (HTTPS)** | **Cloudflare Tunnel (`cloudflared`)** — `docflow.gabrieldevops.dev.br` (`docflow-web:80`), `docflow-api.gabrieldevops.dev.br` (`docflow-api:8000`), `docflow-s3.gabrieldevops.dev.br` (`silo:9000`) | [`infra/docs/catalogo-modulos.md`](../infra/docs/catalogo-modulos.md) |
| **Rede Interna Docker** | `shared-network` (`bridge`, criada em `infra/databases`) | [`infra/databases/modules/env_base/main.tf`](../infra/databases/modules/env_base/main.tf) |
| **Observabilidade & Alertas** | **Prometheus (`:9091`)** coletando `/metrics` da `docflow-api`, **Grafana (`:3000`)** com dashboard *Golden Signals* e alertas provisionados (`docflow-api-down`, `docflow-api-high-5xx`, `docflow-api-high-p95-latency`), **Loki + Alloy** para logs centralizados | [`infra/observability/modules/grafana/files/provisioning/alerting/alerts.yaml`](../infra/observability/modules/grafana/files/provisioning/alerting/alerts.yaml) |
| **IaC & Estado Remoto** | **Terraform `>= 1.8.0`** + **HCP Terraform Cloud** (org `DocFlow`, Local Execution Mode, 4 workspaces: `databases`, `apps`, `tools`, `observability`) | [`infra/README.md`](../infra/README.md) |
| **Gestão de Segredos** | **Infisical** (`env_slug = "prod"`), pastas `/databases`, `/apps`, `/tools`, `/observability` | [`infra/docs/variaveis-e-segredos.md`](../infra/docs/variaveis-e-segredos.md) |
| **Registro de Imagens** | **GHCR**: `ghcr.io/ggabrielrodrigues/docflow-web:<sha7>` e `ghcr.io/ggabrielrodrigues/docflow-server:<sha7>` | [`.github/workflows/deploy-web.yml`](../.github/workflows/deploy-web.yml) |

### Pré-requisitos do Operador

Antes de executar procedimentos manuais via CLI:

1. Estar conectado à VPN **Tailscale** com acesso SSH por chave à VM (`ssh ubuntu@100.102.165.104`).
2. Ter o **Terraform `>= 1.8.0`** instalado e autenticado no HCP Terraform Cloud (`terraform login` ou `TF_TOKEN_app_terraform_io`).
3. Ter o arquivo local `infra/<dominio>/terraform.tfvars` preenchido com a Machine Identity do Infisical (`infisical_client_id`, `infisical_client_secret`, `infisical_workspace_id` — arquivo ignorado pelo Git).
4. Ao operar **diretamente dentro do servidor**, exportar `export TF_VAR_docker_host="unix:///var/run/docker.sock"`. Da estação local, deixar `TF_VAR_docker_host` vazio para usar automaticamente `docker_ssh_host` via Tailscale.

---

## 2. Procedimento de Deploy

```mermaid
flowchart LR
  Merge["Push / Merge na main"] --> CI["CI de Qualidade\n(web-quality / server-quality /\nterraform-ci / sonarqube)"]
  CI --> Build["GitHub Actions (ubuntu-latest)\nBuild & Push GHCR\nTags: :latest, :<sha7>, :<sha>"]
  Build --> Runner["Runner self-hosted no servidor\nTF_VAR_docker_host=unix:///var/run/docker.sock"]
  Runner --> TF["terraform apply -target=...\n-var=<app>_image_tag=<sha7>\n(api roda alembic upgrade head)"]
  TF --> Verify["Verificação Pós-Deploy\n/health, /ready, /metrics,\nGrafana Golden Signals & Loki"]
```

### 2.1. Deploy Automático de Aplicações (`web` e `server`)

O deploy de código de aplicação é disparado automaticamente em todo push para `main`:

- **Frontend (`apps/web/**`):** workflow [`.github/workflows/deploy-web.yml`](../.github/workflows/deploy-web.yml)
  - Constrói `apps/web/Dockerfile` embutindo `VITE_API_BASE_URL` (padrão `https://docflow-api.gabrieldevops.dev.br`, sobrescrevível via repository variable `VITE_API_BASE_URL`) e publica `ghcr.io/ggabrielrodrigues/docflow-web:<sha7>` (e `:latest`).
  - No runner `self-hosted`, executa em `infra/apps`:
    ```bash
    terraform init
    terraform apply -auto-approve \
      -target=module.apps_env.module.web \
      -var="web_image_tag=<sha7>"
    ```
- **Backend & Workers (`apps/server/**`):** workflow [`.github/workflows/deploy-server.yml`](../.github/workflows/deploy-server.yml)
  - Constrói `apps/server/Dockerfile` (Python 3.12 + FFmpeg/`ffprobe` + LibreOffice Writer) e publica a imagem única `ghcr.io/ggabrielrodrigues/docflow-server:<sha7>` usada por `docflow-api`, `docflow-worker-io`, `docflow-worker-cpu` e `docflow-worker-ai`.
  - No runner `self-hosted`, executa em `infra/apps`:
    ```bash
    terraform init
    terraform apply -auto-approve \
      -target=module.apps_env.module.server \
      -var="server_image_tag=<sha7>"
    ```

### 2.2. Migrações de Banco de Dados (Alembic) no Deploy

Em produção (`infra/apps/modules/server/main.tf`), o contêiner `docflow-api` executa automaticamente `alembic upgrade head` (idempotente) antes de subir o Uvicorn:

```text
sh -c "alembic upgrade head && uvicorn docflow.main:app --host 0.0.0.0 --port 8000"
```

Cuidados obrigatórios sempre que uma release de `apps/server` incluir nova revisão em `apps/server/alembic/versions/`:

1. **Padrão expand-and-contract:** escreva migrações retrocompatíveis (adicione colunas como `nullable` ou com `default`, publique o código e somente remova colunas antigas em uma release posterior).
2. **Antes de publicar migrações de alto impacto**, gere um dump rápido de segurança do PostgreSQL (ver [Seção 5.1](#51-estratégia-e-execução-de-backup)).
3. **Verifique a revisão aplicada** após o deploy:
   ```bash
   ssh ubuntu@100.102.165.104 "docker exec docflow-api alembic current"
   ```

### 2.3. Deploy Manual (via `workflow_dispatch` ou CLI)

- **Via GitHub Actions:** na aba **Actions**, selecione *Build and Deploy Web* ou *Build and Deploy Server* e clique em **Run workflow** na branch `main`.
- **Via Terraform CLI (para mudanças de infraestrutura em `infra/`):**
  1. Valide antes com `make -C infra check` (obrigatório conforme `infra/AGENTS.md`).
  2. Respeite a ordem de dependência entre domínios: **`databases` primeiro** (cria `shared-network`), depois **`apps`**, **`tools`** e **`observability`** em qualquer ordem.
  3. Execute:
     ```bash
     cd infra/<dominio>
     terraform init
     terraform plan
     terraform apply
     ```

### 2.4. Checklist de Verificação Pós-Deploy

Execute imediatamente após cada deploy (tempo alvo: ≤ 5 minutos):

```bash
# 1. Confirmar contêineres saudáveis e sem crashloop
ssh ubuntu@100.102.165.104 "docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}'"

# 2. Verificar liveness e readiness da API pública
curl -fsS https://docflow-api.gabrieldevops.dev.br/health
curl -i https://docflow-api.gabrieldevops.dev.br/ready

# 3. Verificar resposta do Frontend
curl -fsSI https://docflow.gabrieldevops.dev.br | head -n 5

# 4. Verificar logs recentes da API e workers + painel Golden Signals no Grafana (http://100.102.165.104:3000)
ssh ubuntu@100.102.165.104 "docker logs --tail=50 docflow-api"
ssh ubuntu@100.102.165.104 "docker logs --tail=30 docflow-worker-io"
```

---

## 3. Procedimento de Rollback

As imagens no GHCR usam tags imutáveis por SHA curto (`<sha7>`), permitindo reversão em menos de **2 minutos** sem reconstruir nada.

### 3.1. Rollback de Frontend (`docflow-web`) ou Backend (`docflow-server`)

1. **Identifique o `<sha7>` estável anterior** no histórico da `main` (`git log --oneline -n 10`) ou na aba *Packages* do repositório no GitHub (`ghcr.io/ggabrielrodrigues/docflow-web` / `docflow-server`).
2. **Aplique o rollback direto via Terraform** (do servidor via SSH ou da estação local via Tailscale):

```bash
cd infra/apps
# Se estiver dentro do servidor on-premise:
export TF_VAR_docker_host="unix:///var/run/docker.sock"

terraform init

# Rollback apenas do Frontend:
terraform apply -target=module.apps_env.module.web -var="web_image_tag=<sha7_estavel>"

# Rollback apenas do Backend (API + 3 workers):
terraform apply -target=module.apps_env.module.server -var="server_image_tag=<sha7_estavel>"
```

3. **Alinhe o estado no Infisical e no Git:**
   - Atualize `web_image_tag` ou `server_image_tag` no Infisical (`/apps`) se o deploy manual divergir da tag padrão.
   - Abra um `git revert <commit_problematico>` na `main` para evitar que o próximo push reintroduza o defeito.

### 3.2. Rollback de Migração de Banco (Alembic)

> [!WARNING]
> **Nunca** execute `alembic downgrade` destrutivo (ex.: `DROP COLUMN` / `DROP TABLE`) em produção sem antes capturar um dump de segurança do estado atual.

- **Cenário A — Migração aditiva (nova coluna/índice/tabela):** na maioria dos casos, **não** é necessário fazer downgrade do banco; apenas reverta a imagem do `docflow-server` para `<sha7_estavel>`.
- **Cenário B — Migração incompatível que precisa ser desfeita:**
  1. Pare temporariamente `docflow-worker-*` e tire backup imediato do estado atual (`pg_dump`).
  2. Antes de reiniciar `docflow-api` com a imagem anterior (pois ela rodaria `alembic upgrade head` novamente se ainda apontasse para a imagem nova), execute o downgrade com a imagem atual:
     ```bash
     docker exec -it docflow-api alembic downgrade -1
     ```
  3. Aplique imediatamente o rollback do `docflow-server` para `<sha7_estavel>` (cuja revisão `head` corresponde ao estado após o downgrade).
  4. Caso o downgrade envolva perda de dados ou corrupção lógica, interrompa e siga o [Procedimento de Restore do PostgreSQL](#52-restore-do-postgresql).

### 3.3. Rollback de Alteração em Infraestrutura (`infra/`)

1. Execute `git revert <sha_da_alteracao_infra>` em um commit limpo.
2. Valide com `make -C infra check`.
3. No domínio afetado (`infra/<dominio>`), execute `terraform plan` (conferindo cuidadosamente se nenhum `docker_volume` será destruído!) e aplique com `terraform apply`.

---

## 4. Rotação de Segredos

> [!IMPORTANT]
> **Comportamento crítico do Terraform no DocFlow (`ignore_changes = [env]`):**
> Os contêineres declarados em `infra/` possuem `lifecycle { ignore_changes = [network_mode, entrypoint, volumes, env] }` para evitar recriações acidentais causadas por metadados do Docker Engine.
> Consequentemente, **apenas editar um segredo no Infisical e rodar `terraform apply` simples NÃO reinjeta o novo valor no contêiner existente**.
> Após atualizar o segredo no Infisical, é obrigatório forçar a recriação controlada do(s) contêiner(es) afetado(s) com **`terraform apply -replace=<endereco_do_recurso>`**.

### 4.1. Cadência Recomendada e Matriz de Impacto

| Segredo (Pasta Infisical) | Cadência | Downtime / Impacto | Recursos Terraform a Recriar (`-replace`) |
| :--- | :--- | :--- | :--- |
| `jwt_secret_key` (`/apps`) | A cada 180 dias ou incidente | **Invalida todas as sessões ativas** (usuários precisarão logar novamente) | `infra/apps`: `module.apps_env.module.server.docker_container.api`, `worker_io`, `worker_cpu`, `worker_ai` |
| `deepgram_api_key`, `gemini_api_key`, `assemblyai_api_key`, `openai_api_key` (`/apps`) | A cada 90–180 dias ou vazamento | **Zero downtime** (criar nova chave antes de revogar a antiga) | `infra/apps`: `module.apps_env.module.server.docker_container.worker_ai` (e `api` se aplicável) |
| `smtp_password` (`/apps`) | A cada 180 dias | **Zero downtime** | `infra/apps`: `module.apps_env.module.server.docker_container.api` e `worker_io` |
| `silo_docflow_app_password` (`/databases`) | A cada 180 dias | Breve interrupção em novos uploads/downloads durante a troca | Silo (`mc admin user`) + `infra/apps`: `api`, `worker_io`, `worker_cpu`, `worker_ai` |
| `silo_loki_password` (`/observability`) | A cada 180 dias | Breve pausa na ingestão de logs | Silo (`mc admin user`) + `infra/observability`: `module.observability_env.module.grafana_loki.docker_container.loki` |
| `postgres_password` (`/databases`) | A cada 180–365 dias (janela de manutenção) | **Janela curta (2–5 min)** *(nota: `infra/apps/main.tf` aplica `urlencode()` automaticamente em caracteres especiais)* | `ALTER USER` no Postgres + `infra/databases` (`postgres`) + `infra/apps` (`api` e workers) |
| `redis_password` (`/databases`) | A cada 180–365 dias (janela de manutenção) | **Janela curta (2–5 min)** *(com `urlencode()` automático em `REDIS_URL`)* | `infra/databases` (`redis`) + `infra/apps` (`api` e workers) |
| `ghcr_token` (`/databases`) | Antes da expiração do PAT | Nenhum para contêineres em execução; afeta próximos pulls | Apenas atualizar no Infisical (`/databases`) |
| `infisical_client_secret` / `TF_API_TOKEN` | A cada 180 dias | Nenhum para contêineres em execução | Atualizar nos **GitHub Actions Secrets** do repositório e nos `terraform.tfvars` locais dos operadores |

### 4.2. Passo a Passo: Rotação de Chaves de IA, SMTP ou `jwt_secret_key`

1. Gere a nova chave forte:
   - Para `jwt_secret_key`: `openssl rand -base64 48` (mínimo 32 bytes de entropia).
   - Para Deepgram / Gemini / SMTP: crie uma **segunda chave ativa** no painel do provedor (mantendo a antiga ativa temporariamente).
2. Atualize o valor na pasta `/apps` (ambiente `prod`) no painel do **Infisical**.
3. Recrie os contêineres consumidores via Terraform em `infra/apps`:
   ```bash
   cd infra/apps
   terraform init

   # Exemplo para rotação de chave de IA (somente worker_ai):
   terraform apply \
     -replace=module.apps_env.module.server.docker_container.worker_ai

   # Exemplo para rotação de jwt_secret_key (API + todos os workers):
   terraform apply \
     -replace=module.apps_env.module.server.docker_container.api \
     -replace=module.apps_env.module.server.docker_container.worker_io \
     -replace=module.apps_env.module.server.docker_container.worker_cpu \
     -replace=module.apps_env.module.server.docker_container.worker_ai
   ```
4. Valide o funcionamento (`/health`, login ou disparo de job de teste) e **somente então revogue a chave antiga** no painel do provedor externo.

### 4.3. Passo a Passo: Rotação de Senha do PostgreSQL (`postgres_password`)

Realize em janela de manutenção combinada:

1. Pause os consumidores de escrita no servidor:
   ```bash
   ssh ubuntu@100.102.165.104 "docker stop docflow-api docflow-worker-io docflow-worker-cpu docflow-worker-ai"
   ```
2. Altere a senha diretamente no PostgreSQL em execução (sem destruir o volume `postgres-data`):
   ```bash
   ssh ubuntu@100.102.165.104 "docker exec -i postgres psql -U <postgres_user> -d <postgres_db> -c \"ALTER USER <postgres_user> WITH PASSWORD '<nova_senha_forte>';\""
   ```
3. Atualize `postgres_password` na pasta `/databases` (`prod`) no **Infisical**.
4. Recrie o contêiner `postgres` (para manter o `env` sincronizado) e os contêineres de `apps/server`:
   ```bash
   cd infra/databases && terraform apply -replace=module.databases_env.module.postgres.docker_container.postgres
   cd ../apps && terraform apply \
     -replace=module.apps_env.module.server.docker_container.api \
     -replace=module.apps_env.module.server.docker_container.worker_io \
     -replace=module.apps_env.module.server.docker_container.worker_cpu \
     -replace=module.apps_env.module.server.docker_container.worker_ai
   ```
5. Valide conectividade via `/ready` e logs sem erro de autenticação.

### 4.4. Passo a Passo: Rotação de Credenciais do Silo S3 (`silo_docflow_app_password`)

1. Atualize a senha do usuário no Silo usando `mc`/`mcli` dentro da rede `shared-network`:
   ```bash
   ssh ubuntu@100.102.165.104
   docker run --rm --network shared-network pgsty/mc:latest sh -c '
     CLI_BIN="mc"; command -v mc >/dev/null 2>&1 || CLI_BIN="mcli"
     $CLI_BIN alias set prod http://silo:9000 "<silo_root_user>" "<silo_root_password>" &&
     $CLI_BIN admin user add prod "<silo_docflow_app_user>" "<nova_secret_key_forte>" &&
     $CLI_BIN admin policy attach prod readwrite --user "<silo_docflow_app_user>"
   '
   ```
2. Atualize `silo_docflow_app_password` na pasta `/databases` (`prod`) no **Infisical**.
3. Recrie os contêineres de `apps/server` com `terraform apply -replace=...` em `infra/apps`.
4. Teste a emissão de URL pré-assinada e download/upload de um arquivo pequeno.

---

## 5. Backup, Restore e Recuperação de Desastre (DR)

### 5.1. Estratégia e Execução de Backup

| Ativo | Onde Vive | Frequência & Retenção | Destino *Off-Site* |
| :--- | :--- | :--- | :--- |
| **Banco PostgreSQL** | Volume `postgres-data` (contêiner `postgres`) | **Diário** (`pg_dump -Fc`), retenção de **30 dias** (`INF-10` / [LGPD Seção 5](./lgpd-governanca-dados.md)) | Storage externo ao servidor on-premise, **criptografado** (ex.: Restic / `age` / GPG → bucket externo ou HD remoto) |
| **Documentos aprovados (`documents`)** | Volume `silo-data` (bucket `documents` com versionamento ativo) | **Diário** (`mc mirror`), retenção conforme temporalidade institucional | Espelhamento criptografado *off-site* |
| **Mídias brutas/processadas (`media-raw`, `media-processed`)** | Volume `silo-data` | Política configurável (prioridade menor que `documents`; mídias expiram conforme `retention_days`) | Opcional conforme capacidade contratada |
| **Estado Terraform (`.tfstate`)** | **HCP Terraform Cloud** | Automático com histórico de versões em cada `apply` | Gerenciado na nuvem (HashiCorp) |
| **Segredos de produção** | **Infisical** | Versionamento nativo de segredos por pasta | Gerenciado na nuvem (Infisical) |

#### Comando de Backup Manual do PostgreSQL (antes de migrações ou manutenções)

```bash
ssh ubuntu@100.102.165.104
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p /var/backups/docflow/postgres

# 1. Gera dump em formato customizado comprimido (-Fc)
docker exec postgres pg_dump -U <postgres_user> -d <postgres_db> -Fc --no-owner \
  > "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump"

# 2. Gera checksum SHA-256 para validação de integridade
sha256sum "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump" \
  > "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump.sha256"

# 3. Criptografa e envia para o destino off-site (exemplo com GPG + rclone)
gpg --batch --yes --symmetric --cipher-algo AES256 \
  "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump"
# rclone copy "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump.gpg" offsite:docflow-backups/postgres/
```

### 5.2. Restore do PostgreSQL

> [!TIP]
> **Teste de restauração periódico (`INF-10`):** execute este procedimento mensalmente em um banco temporário (`docflow_restore_test`) para comprovar que os backups estão íntegros e medir o tempo real de restauração (RTO).

#### Passo a passo para Restore em Produção

1. **Baixe e verifique a integridade do backup escolhido:**
   ```bash
   ssh ubuntu@100.102.165.104
   # Descriptografar se estiver em formato .gpg:
   # gpg --decrypt docflow_<timestamp>.dump.gpg > docflow_<timestamp>.dump

   # Verificar checksum e catálogo interno do dump antes de tocar na produção:
   sha256sum -c docflow_<timestamp>.dump.sha256
   docker cp docflow_<timestamp>.dump postgres:/tmp/restore.dump
   docker exec postgres pg_restore --list /tmp/restore.dump | head -n 30
   ```
2. **Estanque novas escritas** parando a API e os workers:
   ```bash
   docker stop docflow-api docflow-worker-io docflow-worker-cpu docflow-worker-ai
   ```
3. **Capture um backup de emergência do estado atual** (mesmo se parcialmente corrompido, para perícia/reversão):
   ```bash
   docker exec postgres pg_dump -U <postgres_user> -d <postgres_db> -Fc \
     > "/var/backups/docflow/postgres/pre_restore_emergency_$(date -u +%Y%m%dT%H%M%SZ).dump"
   ```
4. **Encerre conexões residuais e restaure o banco limpo:**
   ```bash
   docker exec -i postgres psql -U <postgres_user> -d postgres <<'SQL'
   SELECT pg_terminate_backend(pid)
   FROM pg_stat_activity
   WHERE datname = '<postgres_db>' AND pid <> pg_backend_pid();
   DROP DATABASE IF EXISTS <postgres_db>;
   CREATE DATABASE <postgres_db> OWNER <postgres_user>;
   SQL

   docker exec postgres pg_restore \
     --no-owner \
     --role=<postgres_user> \
     -U <postgres_user> \
     -d <postgres_db> \
     /tmp/restore.dump

   docker exec postgres rm -f /tmp/restore.dump
   ```
5. **Verifique migrações, políticas RLS e conformidade LGPD:**
   - Religar `docflow-api` (que executará `alembic upgrade head` automaticamente) e validar `docker exec docflow-api alembic current`.
   - Confirmar contagem de tabelas críticas (`institutions`, `users`, `documents`, `audit_logs`) e que o RLS multi-tenant segue ativo.
   - **Obrigatório (LGPD — [`docs/lgpd-governanca-dados.md`](./lgpd-governanca-dados.md), Seção 5.1):** caso tenham ocorrido solicitações de exclusão de titulares (`RF-31`) ou expurgo de mídias (`RF-30`) **após** a data do backup restaurado, reaplique essas exclusões imediatamente a partir do registro de requisições LGPD antes de liberar o acesso aos usuários.
6. **Religue os workers e valide o sistema:**
   ```bash
   docker start docflow-worker-io docflow-worker-cpu docflow-worker-ai
   curl -fsS https://docflow-api.gabrieldevops.dev.br/health
   ```

### 5.3. Restore de Objetos no Silo S3

- **Recuperar versão anterior de um documento acidentalmente sobrescrito/removido** (bucket `documents` tem versionamento habilitado em `INF-06`):
  ```bash
  docker run --rm --network shared-network pgsty/mc:latest sh -c '
    CLI_BIN="mc"; command -v mc >/dev/null 2>&1 || CLI_BIN="mcli"
    $CLI_BIN alias set prod http://silo:9000 "<silo_root_user>" "<silo_root_password>" &&
    $CLI_BIN ls --versions prod/documents/<institution_id>/
  '
  # Restaurar versão específica:
  # mc cp --version-id <version_id> prod/documents/<caminho> prod/documents/<caminho>
  ```
- **Restaurar bucket completo a partir do backup *off-site*:**
  ```bash
  docker run --rm --network shared-network -v /var/backups/docflow/silo:/backup pgsty/mc:latest sh -c '
    CLI_BIN="mc"; command -v mc >/dev/null 2>&1 || CLI_BIN="mcli"
    $CLI_BIN alias set prod http://silo:9000 "<silo_root_user>" "<silo_root_password>" &&
    $CLI_BIN mirror --overwrite /backup/documents prod/documents
  '
  ```

### 5.4. Recuperação de Desastre — Reconstruir o Servidor do Zero (`INF-21`)

Em caso de perda total da VM ou hardware do servidor on-premise:

1. **Provisionar nova VM Ubuntu 22.04 LTS** com ≥ 4 vCPUs, ≥ 8 GB RAM (configurar swapfile de 4 GB), ≥ 100 GB disco, Docker Engine + Compose v2 e firewall UFW (`ufw default deny incoming`, liberar `tailscale0`).
2. **Conectar Tailscale e Cloudflare Tunnel (`cloudflared`):**
   - Ingressar na rede Tailscale e atualizar `docker_ssh_host` no Infisical (`/databases`) caso o IP Tailscale mude.
   - Autenticar o túnel `cloudflared` apontando para os hostnames internos na `shared-network`.
3. **Reaplicar os 4 domínios Terraform na ordem obrigatória** (os workspaces no HCP Terraform Cloud já possuem o estado declarativo):
   - 1º `infra/databases` (`shared-network`, `postgres`, `redis`, `silo`, `silo_setup`)
   - 2º Restaurar backup do **PostgreSQL** ([Seção 5.2](#52-restore-do-postgresql)) e do **Silo S3** ([Seção 5.3](#53-restore-de-objetos-no-silo-s3))
   - 3º `infra/apps` (`docflow-web`, `docflow-api`, `docflow-worker-io`, `docflow-worker-cpu`, `docflow-worker-ai`)
   - 4º `infra/tools` (`pgadmin`, `portainer`, `sonarqube`, `mkdocs`) e `infra/observability` (`prometheus`, `grafana`, `grafana-loki`, `grafana-alloy`)
4. **Reinstalar o GitHub Actions self-hosted runner** no servidor e validar um deploy de teste.
5. **Registrar no relatório de DR** o tempo total gasto (RTO real) e a defasagem de dados (RPO real).

---

## 6. Playbooks de Incidentes Comuns

### 6.1. Classificação de Severidade e Alertas Provisionados

| Nível | Critério | Tempo Alvo de Resposta | Exemplos / Alertas Grafana (`INF-15`) |
| :--- | :--- | :--- | :--- |
| **SEV-1 (Crítico)** | Indisponibilidade total da plataforma, perda de dados ou incidente de segurança/LGPD | Imediato (≤ 15 min) | Alerta **`docflow-api-down`** (`up{job="docflow-api"} < 1` por 2 min), **`docflow-api-high-5xx`** (> 5% por 5 min), PostgreSQL corrompido, vazamento suspeito |
| **SEV-2 (Alto)** | Funcionalidade central degradada sem alternativa | ≤ 1 hora | Uploads falhando para todos os tenants, workers parados, provedor de IA fora do ar |
| **SEV-3 (Médio)** | Degradação parcial ou alerta preventivo | ≤ 4 horas | Alerta **`docflow-api-high-p95-latency`** (P95 > 1,5s por 5 min), disco > 80%, fila crescendo com lentidão |
| **SEV-4 (Baixo)** | Problema isolado ou cosmético | Próximo dia útil | Dashboard de observabilidade sem métrica auxiliar |

---

### 6.2. Incidente 1 — API ou Frontend Fora do Ar (`502 Bad Gateway` / `503` / `docflow-api-down`)

- **Sintoma:** alerta `docflow-api-down` ou `docflow-api-high-5xx` no Grafana, ou navegador reportando `502`/`503`/timeout em `docflow.gabrieldevops.dev.br` / `docflow-api.gabrieldevops.dev.br`.
- **Diagnóstico:**
  ```bash
  ssh ubuntu@100.102.165.104
  # 1. Verificar Cloudflare Tunnel
  systemctl status cloudflared --no-pager

  # 2. Verificar estado dos contêineres
  docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.RunningFor}}'

  # 3. Testar conectividade interna direto na VM
  curl -i http://127.0.0.1:8000/health
  curl -i http://127.0.0.1:8000/ready

  # 4. Inspecionar logs da API e bancos (ou Grafana Loki em http://100.102.165.104:3000)
  docker logs --tail=100 docflow-api
  docker logs --tail=50 postgres
  ```
- **Causas comuns & Mitigação:**
  - `cloudflared` parado → `sudo systemctl restart cloudflared` e checar conectividade de saída da VM.
  - `docflow-api` em crashloop logo após deploy (ex.: falha em `alembic upgrade head`) → inspecionar `docker logs docflow-api` e executar [Rollback imediato](#31-rollback-de-frontend-docflow-web-ou-backend-docflow-server).
  - `/ready` retornando `503` com falha em `postgres`, `redis` ou `storage` → checar se o respectivo contêiner em `infra/databases` está ativo e conectado à rede `shared-network` (`docker network inspect shared-network`).

---

### 6.3. Incidente 2 — Falha em Uploads de Vídeos Grandes (até 10 GB)

- **Sintoma:** erro `413 Payload Too Large`, falha de CORS no navegador, `ETag` ausente no `CompleteMultipartUpload` ou `403 Forbidden` em URL pré-assinada.
- **Diagnóstico:**
  ```bash
  # Testar saúde do Silo pelo túnel público
  curl -i https://docflow-s3.gabrieldevops.dev.br/minio/health/live

  # Conferir logs do Silo e relógio da VM (drift > 15 min quebra assinatura S3)
  ssh ubuntu@100.102.165.104 "date -u; timedatectl status | grep synchronized; docker logs --tail=80 silo"
  ```
- **Causas comuns & Mitigação:**
  - **`413 Payload Too Large`:** alguma parte excedeu o limite de **100 MB** do Cloudflare Tunnel Free (ou uma requisição comum à API excedeu `MAX_REQUEST_BODY_BYTES`, padrão 16 MiB). Confirme que uploads de mídia usam multipart em partes de **50 MB** direto no Silo (`DOC-09`).
  - **Erro de CORS / `ETag` ausente:** verifique `MINIO_API_CORS_ALLOW_ORIGIN` no contêiner `silo` e a política CORS do bucket `media-raw` expondo `ETag` e `x-amz-request-id`.
  - **`403` / `RequestTimeTooSkewed`:** sincronize NTP na VM (`sudo timedatectl set-ntp true`) e confirme `silo_public_endpoint` no Infisical (`/databases`).
  - **URL pré-assinada expirada (15 min):** oriente o usuário a clicar em **Retomar upload** (o frontend solicita novas URLs apenas para as partes faltantes).

---

### 6.4. Incidente 3 — Disco do Servidor Acima de 80% (`99 GB` em `/dev/sda1`)

- **Sintoma:** alerta de disco > 80%, erros `No space left on device` no Silo, FFmpeg ou PostgreSQL.
- **Diagnóstico:**
  ```bash
  ssh ubuntu@100.102.165.104
  df -h /
  docker system df
  du -sh /var/lib/docker/volumes/* 2>/dev/null | sort -hr | head -n 10
  ```
- **Ações de Mitigação Segura:**
  1. **Limpar uploads multipart incompletos (> 24h) no Silo:**
     ```bash
     docker run --rm --network shared-network pgsty/mc:latest sh -c '
       CLI_BIN="mc"; command -v mc >/dev/null 2>&1 || CLI_BIN="mcli"
       $CLI_BIN alias set prod http://silo:9000 "<silo_root_user>" "<silo_root_password>" &&
       $CLI_BIN ls --incomplete --recursive prod/media-raw &&
       $CLI_BIN rm --incomplete --recursive --force --older-than 24h prod/media-raw
     '
     ```
  2. **Verificar se as tarefas agendadas do Celery Beat (`WK-11`)** (`cleanup_abandoned_uploads`, `cleanup_temp_files`, `purge_expired_media`) estão sendo executadas normalmente.
  3. **Limpar arquivos temporários órfãos de FFmpeg nos workers** (somente se não houver job ativo em `worker-cpu`):
     ```bash
     docker exec docflow-worker-cpu ls -lh /tmp
     ```
  4. **Remover imagens Docker antigas e cache de build não usados** *(NUNCA rode `docker volume prune` em produção!)*:
     ```bash
     docker image prune -a --filter "until=168h"
     ```
  5. **Prevenção estrutural:** se o volume `silo-data` continuar crescendo legitimamente, anexe um disco virtual adicional (`/dev/sdb`) à VM QEMU conforme [`infra/docs/servidor.md`](../infra/docs/servidor.md) e revise a política de retenção (`RN-14`).

---

### 6.5. Incidente 4 — Fila Celery Crescendo ou Jobs Travados (`PENDING` / `PROCESSING`)

- **Sintoma:** transcrições, compressões, exportações DOCX/PDF ou validações ficam paradas na fila por vários minutos ou falham repetidamente.
- **Diagnóstico:**
  ```bash
  ssh ubuntu@100.102.165.104

  # 1. Checar tamanho das filas no Redis
  docker exec redis redis-cli -a "<redis_password>" LLEN io
  docker exec redis redis-cli -a "<redis_password>" LLEN cpu
  docker exec redis redis-cli -a "<redis_password>" LLEN ai

  # 2. Inspecionar uso de memória do Redis (limite: 512 MB)
  docker exec redis redis-cli -a "<redis_password>" INFO memory | grep -E "used_memory_human|maxmemory_human"

  # 3. Verificar workers conectados e tarefas ativas
  docker exec docflow-worker-io celery -A docflow.worker inspect ping
  docker exec docflow-worker-io celery -A docflow.worker inspect active

  # 4. Consultar logs do worker da fila afetada
  docker logs --tail=100 docflow-worker-cpu
  docker logs --tail=100 docflow-worker-ai
  ```
- **Causas comuns & Mitigação:**
  - **Worker parado ou zumbi:** reinicie apenas o worker afetado (`docker restart docflow-worker-cpu`). Como `acks_late=True` e `task_reject_on_worker_lost=True` estão ativos (`WK-01`), tarefas interrompidas voltam automaticamente para a fila após reinício (respeitando `visibility_timeout=14400s`).
  - **Worker CPU travado em vídeo corrompido ou conversão LibreOffice:** verifique processos `ffmpeg`/`soffice` órfãos dentro de `docflow-worker-cpu`, cancele o job problemático pela API e reinicie o worker.
  - **Redis próximo do limite de 512 MB:** verifique chaves de resultado antigas (`result_expires=86400s` em `celery.py`) e ajuste `redis_memory_limit` no Infisical (`/databases`) se necessário.

---

### 6.6. Incidente 5 — Erro ou Rate Limit em Provedor de IA (Deepgram / Gemini)

- **Sintoma:** jobs na fila `ai` falhando com `429 Too Many Requests` (`TranscriptionRateLimitError`), `401/403` (chave inválida/sem créditos) ou `5xx` persistente do provedor externo.
- **Diagnóstico:**
  - Conferir logs do `docflow-worker-ai` no Grafana Loki (`{container="docflow-worker-ai"}`) filtrando por `request_id` / `job_id`.
  - Verificar status oficial: [status.deepgram.com](https://status.deepgram.com) e [status.cloud.google.com](https://status.cloud.google.com).
  - Confirmar saldo/cota e validade da chave no console do provedor.
- **Mitigação (Troca Rápida para Provedor Reserva — `DOC-06`):**
  1. Caso seja falha de chave/crédito: regularize o faturamento ou rotacione a chave conforme [Seção 4.2](#42-passo-a-passo-rotação-de-chaves-de-ia-smtp-ou-jwt_secret_key).
  2. Caso o provedor principal esteja fora do ar por tempo prolongado:
     - Atualize no **Infisical (`/apps`, `prod`)**:
       - Para LLM: `llm_provider = "openai"` (garantindo `openai_api_key` válida e DPA vigente).
       - Para Transcrição: `transcription_provider = "<adaptador_reserva_habilitado>"` (garantindo chave e DPA vigentes).
     - Recrie `docflow-worker-ai` via Terraform (`terraform apply -replace=module.apps_env.module.server.docker_container.worker_ai`).
     - Reprocesse os jobs que falharam durante a indisponibilidade.

---

### 6.7. Incidente 6 — OOM Kill ou Lentidão Severa na VM (`7.8 GiB RAM`, `Swap: 0B`)

- **Sintoma:** alerta `docflow-api-high-p95-latency`, contêineres reiniciando subitamente com exit code `137` (`OOMKilled`), SSH lento ou API com latência extrema.
- **Diagnóstico:**
  ```bash
  ssh ubuntu@100.102.165.104
  free -h
  docker stats --no-stream
  dmesg -T | grep -i -E "oom|killed process" | tail -n 20
  docker inspect --format '{{.Name}} OOMKilled={{.State.OOMKilled}} ExitCode={{.State.ExitCode}}' $(docker ps -aq)
  ```
- **Mitigação & Prevenção:**
  - Confirmar se `docflow-worker-cpu` respeita o teto de `2048 MB` RAM e concorrência `1` (`infra/apps/modules/server/main.tf`).
  - Pausar temporariamente `docflow-worker-cpu` durante pico crítico para estabilizar a API (`docker pause docflow-worker-cpu`).
  - Se ainda não ativado na VM, criar o swapfile de 4 GB recomendado em [`infra/docs/servidor.md`](../infra/docs/servidor.md):
    ```bash
    sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
    ```

---

### 6.8. Incidente 7 — Estado Bloqueado no HCP Terraform (`Error acquiring the state lock`)

- **Sintoma:** pipeline de deploy ou `terraform apply` falha informando *state lock* no workspace (`databases`, `apps`, `tools` ou `observability`).
- **Diagnóstico & Mitigação:**
  1. **Antes de desbloquear**, confirme na aba **Actions** do GitHub e com o time que **nenhum** `terraform apply` está realmente em execução no workspace (para evitar corrupção de estado).
  2. Somente após confirmar que o processo anterior morreu/foi cancelado, libere o lock pelo painel do **HCP Terraform Cloud** ou via CLI:
     ```bash
     cd infra/<dominio>
     terraform force-unlock <LOCK_ID>
     ```

---

### 6.9. Incidente 8 — Incidente de Segurança ou Vazamento de Dados Pessoais (LGPD)

Em caso de acesso não autorizado, suspeita de quebra de isolamento multi-tenant, vazamento de segredos ou exposição indevida de mídias/transcrições/documentos:

1. **Contenção imediata (≤ 15 min):**
   - Revogue credenciais comprometidas no **Infisical** e rotacione imediatamente (`jwt_secret_key`, chaves S3/IA/banco conforme [Seção 4](#4-rotação-de-segredos)).
   - Se necessário, isole o serviço afetado (ex.: desative temporariamente a rota no Cloudflare Tunnel ou pare o contêiner comprometido).
2. **Preservação de evidências (NÃO apague logs):**
   - Exporte os registros relevantes de `AuditLog` no PostgreSQL (append-only) e os logs do **Grafana Loki** do período afetado.
   - Identifique escopo exato: quais `institution_id`s, categorias de dados pessoais e janela temporal foram impactados.
3. **Notificações obrigatórias (Art. 48 da LGPD e Resolução CD/ANPD nº 15/2024 — [`docs/lgpd-governanca-dados.md`](./lgpd-governanca-dados.md), Seção 9):**
   - Comunicar a(s) **Instituição(ões) Controladora(s)** afetada(s) em até **24 horas** após confirmação do incidente.
   - Apoiar a comunicação formal à **ANPD** e aos titulares no prazo legal de **3 dias úteis** (com prazo complementar de até **20 dias úteis** para detalhamento adicional).
   - Registrar o incidente internamente (retenção obrigatória mínima de **5 anos**) e conduzir *post-mortem* sem culpa com ações preventivas no backlog.

---

## 7. Referências Cruzadas

- [Guia de Desenvolvimento Local (`docs/guia-desenvolvimento-local.md`)](./guia-desenvolvimento-local.md)
- [Infraestrutura como Código (`infra/README.md`)](../infra/README.md) e [Regras de Infra (`infra/AGENTS.md`)](../infra/AGENTS.md)
- [Especificações do Servidor On-Premise (`infra/docs/servidor.md`)](../infra/docs/servidor.md)
- [Inventário de Variáveis e Segredos no Infisical (`infra/docs/variaveis-e-segredos.md`)](../infra/docs/variaveis-e-segredos.md)
- [Catálogo de Módulos e Cloudflare Tunnel (`infra/docs/catalogo-modulos.md`)](../infra/docs/catalogo-modulos.md)
- [Estratégia de Upload Multipart 10 GB (`apps/server/docs/upload-multipart.md`)](../apps/server/docs/upload-multipart.md)
- [Provedores de IA e Plano de Troca (`apps/server/docs/provedores-ia.md`)](../apps/server/docs/provedores-ia.md)
- [Governança de Dados e LGPD (`docs/lgpd-governanca-dados.md`)](./lgpd-governanca-dados.md)
