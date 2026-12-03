# Runbook de produção

Os procedimentos para operar o DocFlow em produção: deploy, rollback, rotação de
segredos, backup e restauração, e a resposta aos incidentes mais comuns. A organização
da infraestrutura está em [Infraestrutura](../infra/README.md); o ambiente local, no
[Guia de desenvolvimento local](guia-desenvolvimento-local.md).

> [!CAUTION]
> - Nunca altere contêineres à mão (`docker run`, `docker rm`) fora do Terraform, salvo
>   numa contenção de emergência — e reconcilie pelo Terraform logo depois.
> - Nunca salve senhas, tokens, `.env` ou `terraform.tfvars` no Git. Os segredos de
>   produção vivem só no Infisical.

## O ambiente de produção

| Componente | Detalhe | Onde ver mais |
| :--- | :--- | :--- |
| Servidor | VM Ubuntu 22.04, 4 vCPUs, 7,8 GiB de memória sem swap, 99 GB de disco | [Servidor](../infra/docs/servidor.md) |
| Acesso privado | Tailscale (`100.102.165.104`): SSH por chave, console do Silo (9001), Grafana, Prometheus (9091), pgAdmin, Portainer (9443), SonarQube (9002) e hub de documentação (8090) | [Catálogo de módulos](../infra/docs/catalogo-modulos.md) |
| Acesso público | Cloudflare Tunnel: `docflow.gabrieldevops.dev.br` (web), `docflow-api.gabrieldevops.dev.br` (API) e `docflow-s3.gabrieldevops.dev.br` (Silo) | [Catálogo de módulos](../infra/docs/catalogo-modulos.md#acesso-público) |
| Observabilidade | Prometheus coleta o `/metrics` da API; Grafana com o painel *Golden Signals* e alertas; Loki e Alloy para logs | [`alerts.yaml`](../infra/observability/modules/grafana/files/provisioning/alerting/alerts.yaml) |
| Terraform | HCP Terraform, organização `DocFlow`, workspaces `databases`, `apps`, `tools` e `observability` | [Infraestrutura](../infra/README.md) |
| Segredos | Infisical, ambiente `prod`, uma pasta por domínio | [Variáveis e segredos](../infra/docs/variaveis-e-segredos.md) |
| Imagens | `ghcr.io/ggabrielrodrigues/docflow-web` e `docflow-server`, com as tags `latest`, SHA curto e SHA completo | Workflows `deploy-web.yml` e `deploy-server.yml` |

### Antes de operar pela linha de comando

1. Esteja no Tailscale, com acesso SSH por chave (`ssh ubuntu@100.102.165.104`).
2. Tenha o Terraform 1.8 ou superior, autenticado no HCP Terraform (`terraform login`).
3. Tenha o `infra/<domínio>/terraform.tfvars` com as credenciais do Infisical.
4. Dentro do servidor, exporte `TF_VAR_docker_host="unix:///var/run/docker.sock"`. Da
   sua máquina, deixe vazio: o Terraform usa o SSH pelo Tailscale.

## Deploy

```mermaid
flowchart LR
  M["Push na main"] --> B["GitHub Actions<br/>build e push no GHCR"]
  B --> R["Runner no servidor<br/>terraform apply -target"]
  R --> V["Verificação<br/>/health, logs e Grafana"]
```

### Aplicações

Um push na `main` que mude `apps/web/**` ou `apps/server/**` dispara o deploy
correspondente:

- **Web** (`deploy-web.yml`): gera a imagem com `VITE_API_BASE_URL` embutido (padrão
  `https://docflow-api.gabrieldevops.dev.br`, sobrescrito pela variável de repositório
  de mesmo nome) e aplica no runner do servidor:

  ```bash
  terraform apply -auto-approve -target=module.apps_env.module.web -var="web_image_tag=<sha7>"
  ```

- **Backend** (`deploy-server.yml`): gera a imagem única — Python, FFmpeg e LibreOffice
  Writer — usada pela API e pelos três workers:

  ```bash
  terraform apply -auto-approve -target=module.apps_env.module.server -var="server_image_tag=<sha7>"
  ```

Os dois workflows também podem ser disparados à mão, na aba **Actions**, com **Run
workflow** na `main`.

### Migrações

O contêiner `docflow-api` roda `alembic upgrade head` antes de subir o Uvicorn. Numa
release com migração nova:

1. Escreva migrações compatíveis com a versão anterior do código (*expand and
   contract*): colunas novas são opcionais ou têm padrão, e colunas antigas só saem
   numa release seguinte.
2. Antes de uma migração de alto impacto, faça um
   [backup manual](#backup-manual-do-banco).
3. Depois do deploy, confira a revisão aplicada:

   ```bash
   ssh ubuntu@100.102.165.104 "docker exec docflow-api alembic current"
   ```

> [!WARNING]
> Nunca renomeie nem reescreva uma migração que já está na `main`: o deploy gravou o
> identificador dela no banco de produção.

### Infraestrutura

1. Valide com `make -C infra check`.
2. Aplique `databases` antes dos demais domínios, se ele mudou.
3. No domínio alterado:

   ```bash
   cd infra/<domínio>
   terraform init
   terraform plan
   terraform apply
   ```

### Verificação depois do deploy

```bash
# Contêineres no ar, sem reinícios em loop
ssh ubuntu@100.102.165.104 "docker ps --format 'table {{.Names}}\t{{.Status}}\t{{.Image}}'"

# API e web respondendo
curl -fsS https://docflow-api.gabrieldevops.dev.br/health
curl -fsSI https://docflow.gabrieldevops.dev.br | head -n 5

# Logs recentes; depois, o painel Golden Signals no Grafana
ssh ubuntu@100.102.165.104 "docker logs --tail=50 docflow-api"
ssh ubuntu@100.102.165.104 "docker logs --tail=30 docflow-worker-io"
```

> [!NOTE]
> Não use o `/ready` para verificar o deploy: as verificações dele ainda não foram
> implementadas, e ele sempre responde `503`.

## Rollback

As imagens têm tags imutáveis pelo SHA curto, então voltar uma versão não exige
build.

### Web ou backend

1. Ache o SHA estável anterior no histórico da `main` (`git log --oneline -n 10`) ou
   nos pacotes do repositório no GitHub.
2. Aplique a tag antiga:

   ```bash
   cd infra/apps
   terraform init
   terraform apply -target=module.apps_env.module.web -var="web_image_tag=<sha7_estavel>"
   terraform apply -target=module.apps_env.module.server -var="server_image_tag=<sha7_estavel>"
   ```

3. Faça um `git revert` do commit problemático na `main`, para o próximo push não
   trazer o defeito de volta.

### Migração

> [!WARNING]
> Nunca rode um `alembic downgrade` destrutivo em produção sem antes fazer um backup.

- **Migração aditiva** (coluna, índice ou tabela nova): em geral basta voltar a imagem
  do backend.
- **Migração que precisa ser desfeita:**
  1. Pare os workers e faça um [backup manual](#backup-manual-do-banco).
  2. Com a imagem **atual** ainda no ar, desfaça a migração — a imagem antiga não
     conhece a revisão nova:

     ```bash
     docker exec -it docflow-api alembic downgrade -1
     ```

  3. Volte imediatamente a imagem do backend para o SHA estável.
  4. Se o downgrade perder dados, pare e siga a
     [restauração do banco](#restauração-do-banco).

### Infraestrutura

1. Faça `git revert` da mudança.
2. Valide com `make -C infra check`.
3. No domínio afetado, rode `terraform plan` — confira que nenhum `docker_volume` será
   destruído — e depois `terraform apply`.

## Rotação de segredos

> [!IMPORTANT]
> Os contêineres têm `env` em `ignore_changes`. Mudar um segredo no Infisical e rodar
> `terraform apply` **não** atualiza o contêiner: recrie-o com
> `terraform apply -replace=<endereço>`.

| Segredo (pasta) | Quando trocar | Impacto | Recriar |
| :--- | :--- | :--- | :--- |
| `jwt_secret_key` (`/apps`) | A cada 180 dias ou num incidente | Derruba todas as sessões | `api`, `worker_io`, `worker_cpu`, `worker_ai` |
| `deepgram_api_key`, `gemini_api_key` (`/apps`) | A cada 90 a 180 dias ou num vazamento | Nenhum, se a chave nova for criada antes de revogar a antiga | `worker_ai` e `api` |
| `smtp_password` (`/apps`) | A cada 180 dias | Nenhum | `api` e `worker_io` |
| `silo_docflow_app_password` (`/databases`) | A cada 180 dias | Breve falha em envios, downloads e na ingestão de logs | Usuário no Silo, os quatro contêineres do backend e o Loki |
| `postgres_password` (`/databases`) | A cada 180 a 365 dias, em janela de manutenção | 2 a 5 minutos fora do ar | `ALTER USER`, `postgres` e os quatro contêineres do backend |
| `redis_password` (`/databases`) | A cada 180 a 365 dias, em janela de manutenção | 2 a 5 minutos fora do ar | `redis` e os quatro contêineres do backend |
| `ghcr_token` (`/databases`) | Antes de o token expirar | Só os próximos pulls | Nada; basta atualizar no Infisical |
| `infisical_client_secret` e token do HCP | A cada 180 dias | Nenhum | Atualizar nos segredos do GitHub Actions e nos `terraform.tfvars` |

Os endereços dos contêineres do backend são
`module.apps_env.module.server.docker_container.<api|worker_io|worker_cpu|worker_ai>`.
O Terraform aplica `urlencode()` nas senhas do PostgreSQL e do Redis ao montar as URLs
de conexão, então caracteres especiais são aceitos.

### Chaves de IA, e-mail ou `jwt_secret_key`

1. Gere o valor novo. Para o JWT: `openssl rand -base64 48`. Para provedores, crie uma
   segunda chave no painel, mantendo a antiga ativa.
2. Atualize a chave na pasta `/apps` do Infisical.
3. Recrie os contêineres:

   ```bash
   cd infra/apps
   # chave de IA
   terraform apply \
     -replace=module.apps_env.module.server.docker_container.worker_ai \
     -replace=module.apps_env.module.server.docker_container.api

   # jwt_secret_key
   terraform apply \
     -replace=module.apps_env.module.server.docker_container.api \
     -replace=module.apps_env.module.server.docker_container.worker_io \
     -replace=module.apps_env.module.server.docker_container.worker_cpu \
     -replace=module.apps_env.module.server.docker_container.worker_ai
   ```

4. Teste (login, um job de teste) e **só então** revogue a chave antiga no provedor.

### Senha do PostgreSQL

Em janela de manutenção:

1. Pare a API e os workers:

   ```bash
   ssh ubuntu@100.102.165.104 "docker stop docflow-api docflow-worker-io docflow-worker-cpu docflow-worker-ai"
   ```

2. Troque a senha no banco em execução:

   ```bash
   ssh ubuntu@100.102.165.104 "docker exec -i postgres psql -U <postgres_user> -d <postgres_db> -c \"ALTER USER <postgres_user> WITH PASSWORD '<nova_senha>';\""
   ```

3. Atualize `postgres_password` na pasta `/databases`.
4. Recrie o PostgreSQL e o backend:

   ```bash
   cd infra/databases && terraform apply -replace=module.databases_env.module.postgres.docker_container.postgres
   cd ../apps && terraform apply \
     -replace=module.apps_env.module.server.docker_container.api \
     -replace=module.apps_env.module.server.docker_container.worker_io \
     -replace=module.apps_env.module.server.docker_container.worker_cpu \
     -replace=module.apps_env.module.server.docker_container.worker_ai
   ```

5. Confira os logs da API: não pode haver erro de autenticação no banco.

### Credenciais do Silo

> [!WARNING]
> O Loki usa as mesmas credenciais da aplicação no Silo. Trocar
> `silo_docflow_app_password` sem atualizar também `silo_loki_password` (pasta
> `/observability`) e recriar o Loki para a ingestão de logs.

1. Troque a senha do usuário no Silo, pela rede interna:

   ```bash
   ssh ubuntu@100.102.165.104
   docker run --rm --network shared-network pgsty/mc:latest sh -c '
     CLI_BIN="mc"; command -v mc >/dev/null 2>&1 || CLI_BIN="mcli"
     $CLI_BIN alias set prod http://silo:9000 "<silo_root_user>" "<silo_root_password>" &&
     $CLI_BIN admin user add prod "<silo_docflow_app_user>" "<nova_senha>" &&
     $CLI_BIN admin policy attach prod readwrite --user "<silo_docflow_app_user>"
   '
   ```

2. Atualize `silo_docflow_app_password` em `/databases` e `silo_loki_password` em
   `/observability`.
3. Recrie os quatro contêineres do backend (`infra/apps`) e o Loki
   (`infra/observability`,
   `-replace=module.observability_env.module.grafana_loki.docker_container.loki`).
4. Teste um envio e um download pequenos e confira se os logs voltaram ao Grafana.

## Backup e restauração

| O quê | Onde vive | Backup | Destino |
| :--- | :--- | :--- | :--- |
| PostgreSQL | Volume `postgres-data` | Diário com `pg_dump -Fc`, 30 dias de retenção | Fora do servidor, criptografado |
| Documentos exportados | Bucket `documents` (com versionamento) | Diário com `mc mirror` | Fora do servidor, criptografado |
| Mídias | Bucket `media-raw` | Opcional, conforme a capacidade; expiram pela retenção | — |
| Estado do Terraform | HCP Terraform | Automático, com histórico a cada `apply` | Nuvem da HashiCorp |
| Segredos | Infisical | Versionamento por pasta | Nuvem do Infisical |

> [!WARNING]
> Os backups diários do banco e dos documentos são a política, mas **não estão
> automatizados** no repositório. Até que estejam, rode o backup manual com
> regularidade e sempre antes de manutenções.

### Backup manual do banco

```bash
ssh ubuntu@100.102.165.104
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p /var/backups/docflow/postgres

# Dump comprimido
docker exec postgres pg_dump -U <postgres_user> -d <postgres_db> -Fc --no-owner \
  > "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump"

# Checksum para validar a integridade
sha256sum "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump" \
  > "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump.sha256"

# Criptografa e envia para fora do servidor
gpg --batch --yes --symmetric --cipher-algo AES256 \
  "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump"
# rclone copy "/var/backups/docflow/postgres/docflow_${TIMESTAMP}.dump.gpg" offsite:docflow-backups/postgres/
```

### Restauração do banco

> [!TIP]
> Teste a restauração todo mês num banco temporário (`docflow_restore_test`), para
> provar que os backups funcionam e medir quanto tempo a restauração leva.

1. Verifique o backup antes de tocar na produção:

   ```bash
   ssh ubuntu@100.102.165.104
   # gpg --decrypt docflow_<timestamp>.dump.gpg > docflow_<timestamp>.dump
   sha256sum -c docflow_<timestamp>.dump.sha256
   docker cp docflow_<timestamp>.dump postgres:/tmp/restore.dump
   docker exec postgres pg_restore --list /tmp/restore.dump | head -n 30
   ```

2. Pare as escritas:

   ```bash
   docker stop docflow-api docflow-worker-io docflow-worker-cpu docflow-worker-ai
   ```

3. Faça um backup de emergência do estado atual, mesmo corrompido:

   ```bash
   docker exec postgres pg_dump -U <postgres_user> -d <postgres_db> -Fc \
     > "/var/backups/docflow/postgres/pre_restore_emergency_$(date -u +%Y%m%dT%H%M%SZ).dump"
   ```

4. Encerre as conexões e restaure num banco limpo:

   ```bash
   docker exec -i postgres psql -U <postgres_user> -d postgres <<'SQL'
   SELECT pg_terminate_backend(pid)
   FROM pg_stat_activity
   WHERE datname = '<postgres_db>' AND pid <> pg_backend_pid();
   DROP DATABASE IF EXISTS <postgres_db>;
   CREATE DATABASE <postgres_db> OWNER <postgres_user>;
   SQL

   docker exec postgres pg_restore --no-owner --role=<postgres_user> \
     -U <postgres_user> -d <postgres_db> /tmp/restore.dump
   docker exec postgres rm -f /tmp/restore.dump
   ```

5. Confira o resultado:
   - Suba a `docflow-api` (ela aplica as migrações) e rode `alembic current`.
   - Confira a contagem das tabelas principais (`institutions`, `users`, `documents`,
     `audit_logs`) e se o RLS continua ativo.
   - Reaplique os pedidos de exclusão de titulares e os expurgos de mídia feitos
     **depois** da data do backup, antes de liberar o acesso (veja
     [Governança de dados e LGPD](lgpd-governanca-dados.md#retenção-e-eliminação)).

6. Religue os workers e verifique:

   ```bash
   docker start docflow-worker-io docflow-worker-cpu docflow-worker-ai
   curl -fsS https://docflow-api.gabrieldevops.dev.br/health
   ```

### Restauração no Silo

O bucket `documents` tem versionamento. Para recuperar uma versão anterior de um
arquivo:

```bash
docker run --rm --network shared-network pgsty/mc:latest sh -c '
  CLI_BIN="mc"; command -v mc >/dev/null 2>&1 || CLI_BIN="mcli"
  $CLI_BIN alias set prod http://silo:9000 "<silo_root_user>" "<silo_root_password>" &&
  $CLI_BIN ls --versions prod/documents/<institution_id>/
'
# mc cp --version-id <version_id> prod/documents/<caminho> prod/documents/<caminho>
```

Para restaurar o bucket inteiro a partir do backup externo:

```bash
docker run --rm --network shared-network -v /var/backups/docflow/silo:/backup pgsty/mc:latest sh -c '
  CLI_BIN="mc"; command -v mc >/dev/null 2>&1 || CLI_BIN="mcli"
  $CLI_BIN alias set prod http://silo:9000 "<silo_root_user>" "<silo_root_password>" &&
  $CLI_BIN mirror --overwrite /backup/documents prod/documents
'
```

### Reconstruir o servidor do zero

1. Crie uma VM Ubuntu 22.04 com pelo menos 4 vCPUs, 8 GB de memória (com swap de
   4 GB) e 100 GB de disco, com Docker e o firewall recusando entradas fora da
   `tailscale0`.
2. Conecte o Tailscale — atualize `docker_ssh_host` em `/databases` se o IP mudar — e o
   `cloudflared`, apontando os três hostnames para os contêineres.
3. Aplique os domínios em ordem; o estado já está no HCP Terraform:
   1. `infra/databases`.
   2. Restaure o [banco](#restauração-do-banco) e o [Silo](#restauração-no-silo).
   3. `infra/apps`.
   4. `infra/tools` e `infra/observability`.
4. Reinstale o runner do GitHub Actions no servidor e faça um deploy de teste.
5. Registre quanto tempo a recuperação levou e quantos dados foram perdidos.

## Incidentes

### Severidade

| Nível | Critério | Resposta | Exemplos |
| :--- | :--- | :--- | :--- |
| SEV-1 | Plataforma fora do ar, perda de dados ou incidente de segurança | Até 15 min | Alertas *API indisponível* (por 2 min) ou *erros 5xx acima de 5%* (por 5 min); banco corrompido; vazamento |
| SEV-2 | Função central degradada, sem alternativa | Até 1 hora | Envios falhando para todos, workers parados, provedor de IA fora do ar |
| SEV-3 | Degradação parcial ou risco | Até 4 horas | Alerta de *latência P95 acima de 1,5 s* (por 5 min), disco acima de 80%, fila crescendo |
| SEV-4 | Problema isolado ou cosmético | Próximo dia útil | Painel sem uma métrica auxiliar |

### API ou web fora do ar

**Sintomas:** alerta de API indisponível ou de erros 5xx; o navegador mostra `502`,
`503` ou timeout.

```bash
ssh ubuntu@100.102.165.104
systemctl status cloudflared --no-pager                          # túnel
docker ps -a --format 'table {{.Names}}\t{{.Status}}\t{{.RunningFor}}'
curl -i http://127.0.0.1:8000/health                              # API direto na VM
docker logs --tail=100 docflow-api
docker logs --tail=50 postgres
```

- **`cloudflared` parado:** `sudo systemctl restart cloudflared` e confira a saída de
  rede da VM.
- **API reiniciando em loop depois de um deploy**, por exemplo numa migração que
  falhou: leia `docker logs docflow-api` e faça o [rollback](#rollback).
- **Banco, Redis ou Silo fora:** confira se o contêiner está no ar e na rede
  (`docker network inspect shared-network`).

### Falha nos envios de vídeo

**Sintomas:** `413`, erro de CORS no navegador, `ETag` ausente ao concluir o envio ou
`403` na URL assinada.

```bash
curl -i https://docflow-s3.gabrieldevops.dev.br/minio/health/live
# Relógio da VM: diferença acima de 15 min invalida as assinaturas S3
ssh ubuntu@100.102.165.104 "date -u; timedatectl status | grep synchronized; docker logs --tail=80 silo"
```

- **`413`:** uma requisição passou de 100 MB, o limite do Cloudflare Tunnel, ou uma
  requisição à API passou de `MAX_REQUEST_BODY_BYTES` (16 MiB). As mídias devem ir em
  partes de 50 MiB direto ao Silo.
- **CORS ou `ETag` ausente:** confira `MINIO_API_CORS_ALLOW_ORIGIN` no contêiner `silo`.
- **`403` ou `RequestTimeTooSkewed`:** sincronize o relógio
  (`sudo timedatectl set-ntp true`) e confira `silo_public_endpoint` em `/databases`.
- **URL expirada (15 min):** o usuário clica em **Retomar envio**; o frontend pede URLs
  novas só para as partes que faltam.

O fluxo completo está em [Upload de mídias grandes](../apps/server/docs/upload-multipart.md).

### Disco acima de 80%

**Sintomas:** `No space left on device` no Silo, no FFmpeg ou no PostgreSQL. Não há
alerta de disco provisionado: acompanhe com `df -h`.

```bash
ssh ubuntu@100.102.165.104
df -h /
docker system df
du -sh /var/lib/docker/volumes/* 2>/dev/null | sort -hr | head -n 10
```

1. Remova envios multipart incompletos com mais de 24 horas — sem o Celery Beat em
   produção, isso não acontece sozinho:

   ```bash
   docker run --rm --network shared-network pgsty/mc:latest sh -c '
     CLI_BIN="mc"; command -v mc >/dev/null 2>&1 || CLI_BIN="mcli"
     $CLI_BIN alias set prod http://silo:9000 "<silo_root_user>" "<silo_root_password>" &&
     $CLI_BIN ls --incomplete --recursive prod/media-raw &&
     $CLI_BIN rm --incomplete --recursive --force --older-than 24h prod/media-raw
   '
   ```

2. Se não houver job em execução no worker `cpu`, confira os temporários
   (`docker exec docflow-worker-cpu ls -lh /tmp`).
3. Remova imagens antigas:

   ```bash
   docker image prune -a --filter "until=168h"
   ```

   > [!CAUTION]
   > Nunca rode `docker volume prune` em produção.

4. Se o `silo-data` crescer de forma legítima, anexe um segundo disco à VM (veja
   [Servidor](../infra/docs/servidor.md#disco-e-mídias)) e revise a retenção das
   instituições.

### Fila crescendo ou jobs parados

**Sintomas:** transcrições, compressões ou exportações paradas na fila ou falhando em
sequência.

```bash
ssh ubuntu@100.102.165.104
# Tamanho das filas
docker exec redis redis-cli -a "<redis_password>" LLEN io
docker exec redis redis-cli -a "<redis_password>" LLEN cpu
docker exec redis redis-cli -a "<redis_password>" LLEN ai
# Memória do Redis (limite em redis_memory_limit)
docker exec redis redis-cli -a "<redis_password>" INFO memory | grep -E "used_memory_human|maxmemory_human"
# Workers vivos e tarefas em execução
docker exec docflow-worker-io celery -A docflow.worker inspect ping
docker exec docflow-worker-io celery -A docflow.worker inspect active
docker logs --tail=100 docflow-worker-cpu
docker logs --tail=100 docflow-worker-ai
```

- **Worker travado:** reinicie só ele (`docker restart docflow-worker-cpu`). Com
  `task_acks_late` e `task_reject_on_worker_lost`, as tarefas interrompidas voltam para
  a fila (o `visibility_timeout` é de 4 horas).
- **FFmpeg ou LibreOffice preso num arquivo ruim:** cancele o job pela API e reinicie
  o worker `cpu`.
- **Redis perto do limite:** os resultados expiram em 24 horas (`result_expires`); se
  preciso, aumente `redis_memory_limit` em `/databases` e recrie o Redis.

### Erros no provedor de IA

**Sintomas:** jobs da fila `ai` falhando com `429` (`TranscriptionRateLimitError`),
`401` ou `403` (chave inválida ou sem crédito) ou `5xx` persistente.

- Procure os logs no Loki (`{container="docflow-worker-ai"}`), pelo `job_id`.
- Veja o status do [Deepgram](https://status.deepgram.com) e do
  [Google Cloud](https://status.cloud.google.com), e o saldo da conta.
- **Chave ou crédito:** regularize e, se preciso, faça a
  [rotação](#chaves-de-ia-e-mail-ou-jwt_secret_key).
- **Provedor fora do ar por muito tempo:** não há adaptador reserva implementado —
  AssemblyAI e OpenAI são só planos. Aguarde a volta e reprocesse os jobs que falharam
  (`POST /api/v1/jobs/{job_id}/retry`).

### Falta de memória ou lentidão

**Sintomas:** alerta de latência P95, contêineres reiniciando com código `137`
(`OOMKilled`), SSH lento.

```bash
ssh ubuntu@100.102.165.104
free -h
docker stats --no-stream
dmesg -T | grep -i -E "oom|killed process" | tail -n 20
docker inspect --format '{{.Name}} OOMKilled={{.State.OOMKilled}} ExitCode={{.State.ExitCode}}' $(docker ps -aq)
```

- Só o worker `cpu` tem limite de memória (2 GB). Num pico, pause-o para estabilizar a
  API: `docker pause docflow-worker-cpu`.
- Se a VM ainda não tem swap, crie o arquivo de 4 GB:

  ```bash
  sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
  echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
  ```

### Estado do Terraform travado

**Sintoma:** `Error acquiring the state lock` num deploy ou `terraform apply`.

1. **Antes de destravar**, confirme na aba **Actions** e com o time que nenhum `apply`
   está rodando nesse workspace.
2. Só então libere o lock pelo painel do HCP Terraform ou pela CLI:

   ```bash
   cd infra/<domínio>
   terraform force-unlock <LOCK_ID>
   ```

### Incidente de segurança ou vazamento

Acesso indevido, suspeita de quebra do isolamento entre instituições, segredo vazado
ou exposição de mídias, transcrições ou documentos:

1. **Contenha em até 15 minutos:** revogue e troque as credenciais afetadas (veja
   [Rotação de segredos](#rotação-de-segredos)); se preciso, tire a rota do túnel ou
   pare o contêiner comprometido.
2. **Preserve as evidências — não apague logs:** exporte a auditoria do período e os
   logs do Loki, e levante quais instituições, dados e janela de tempo foram afetados.
3. **Comunique:** avise as instituições afetadas em até 24 horas e apoie a comunicação
   à ANPD e aos titulares em até 3 dias úteis. Os prazos e o registro obrigatório estão
   em [Governança de dados e LGPD](lgpd-governanca-dados.md#incidentes-de-segurança).
4. Registre o incidente e faça um *post-mortem* sem culpados, com ações no backlog.

## Referências

- Issues: DOC-09, DOC-15, INF-06, INF-10, INF-15, INF-21, WK-01, WK-11
