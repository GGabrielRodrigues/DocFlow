# Catálogo de módulos

Cada serviço que o Terraform sobe no servidor: em que domínio fica, que contêiner cria
e por onde é acessado. Consulte para achar o módulo de um serviço ou o endereço de um
contêiner. A organização geral está em [Infraestrutura](../README.md).

## Serviços por domínio

Todos os contêineres estão na rede `shared-network` e se encontram pelo nome do
contêiner.

| Domínio | Módulo | Contêiner | Endereço interno | Porta no servidor | O que é |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `databases` | `postgres` | `postgres` | `postgres:5432` | — | PostgreSQL 16.2 |
| `databases` | `redis` | `redis` | `redis:6379` | `redis_port` | Redis 7: fila do Celery, sessões e limites de taxa |
| `databases` | `silo` | `silo` | `silo:9000` (S3), `silo:9001` (console) | 9000 e 9001 | Armazenamento S3 compatível com MinIO |
| `apps` | `web` | `docflow-web` | `docflow-web:80` | — | Frontend React servido pelo Nginx |
| `apps` | `server` | `docflow-api` | `docflow-api:8000` | — | API FastAPI; aplica as migrações ao subir |
| `apps` | `server` | `docflow-worker-io` | — | — | Worker da fila `io` |
| `apps` | `server` | `docflow-worker-cpu` | — | — | Worker da fila `cpu` (FFmpeg e LibreOffice) |
| `apps` | `server` | `docflow-worker-ai` | — | — | Worker da fila `ai` (Deepgram e Gemini) |
| `tools` | `pgadmin` | `pgadmin` | `pgadmin:80` | `pgadmin_port` | Administração do PostgreSQL |
| `tools` | `portainer` | `portainer` | `portainer:9443` | 9443 | Administração dos contêineres |
| `tools` | `sonarqube` | `sonarqube` | `sonarqube:9000` | 9002 | Análise estática de código |
| `tools` | `mkdocs` | `docflow-docs` | `docflow-docs:8080` | `mkdocs_port` (8090) | Hub de documentação |
| `observability` | `grafana` | `grafana` | `grafana:3000` | `grafana_port` | Painéis e alertas |
| `observability` | `grafana_loki` | `grafana-loki` | `grafana-loki:3100` | `loki_port` | Logs, guardados no bucket `loki-data` do Silo |
| `observability` | `grafana_alloy` | `grafana-alloy` | — | — | Coleta os logs dos contêineres |
| `observability` | `prometheus` | `prometheus` | `prometheus:9090` | 9091 | Métricas |

As portas no servidor não passam pelo túnel: o acesso a elas é pela rede do Tailscale.
O acesso público passa pelo Cloudflare Tunnel (veja [abaixo](#acesso-público)).

## Uma imagem, quatro contêineres

O backend tem um único `Dockerfile` (`apps/server/Dockerfile`). O módulo
`apps/modules/server` baixa a imagem uma vez e cria quatro contêineres que só mudam no
comando:

| Contêiner | Comando |
| :--- | :--- |
| `docflow-api` | `alembic upgrade head && uvicorn docflow.main:app --host 0.0.0.0 --port 8000` |
| `docflow-worker-io` | `celery -A docflow.worker worker -Q io` |
| `docflow-worker-cpu` | `celery -A docflow.worker worker -Q cpu` |
| `docflow-worker-ai` | `celery -A docflow.worker worker -Q ai` |

Os quatro recebem as mesmas variáveis de ambiente. Só o `docflow-worker-cpu` tem
limites: 2 GB de memória e 1024 *CPU shares*, para que uma conversão de vídeo não
esgote a memória do servidor.

> [!WARNING]
> Não há contêiner do Celery Beat em produção. As rotinas agendadas — retenção de
> mídias, limpeza de envios abandonados, limpeza de temporários e consolidação do
> consumo — estão no código, mas não rodam até que um contêiner
> `celery -A docflow.worker beat` seja adicionado ao módulo `server`.

A web tem o próprio `Dockerfile` (`apps/web/Dockerfile`) e o módulo `apps/modules/web`.
As imagens ficam no GitHub Container Registry, e os workflows de deploy trocam a tag
(`server_image_tag`, `web_image_tag`) a cada build.

## Armazenamento no Silo

O contêiner de setup do Silo cria os buckets e o usuário da aplicação:

| Bucket | Conteúdo |
| :--- | :--- |
| `media-raw` | Mídias enviadas pelos usuários e as versões comprimidas |
| `media-processed` | Reservado: nenhum fluxo grava nele hoje; a retenção só o limpa |
| `documents` | Documentos exportados (DOCX e PDF) |
| `loki-data` | Logs do Loki |

> [!NOTE]
> O setup cria um único usuário de aplicação (`silo_docflow_app_user`), com acesso de
> leitura e escrita. O Loki usa as mesmas credenciais: trocar a senha desse usuário
> derruba a API e os logs juntos.

## Acesso público

O Cloudflare Tunnel publica três endereços, com DNS e HTTPS da Cloudflare, sem abrir
portas no roteador:

```mermaid
flowchart LR
  U["Navegador"] -->|HTTPS| CF["Cloudflare"]
  CF <-->|túnel de saída| T["cloudflared<br/>no servidor"]
  T -->|docflow.gabrieldevops.dev.br| W["docflow-web:80"]
  T -->|docflow-api.gabrieldevops.dev.br| A["docflow-api:8000"]
  T -->|docflow-s3.gabrieldevops.dev.br| S["silo:9000"]
```

O endereço S3 existe porque o navegador envia as mídias direto ao Silo, com URLs
assinadas pela API (veja
[Upload de mídias grandes](../../apps/server/docs/upload-multipart.md)).

> [!NOTE]
> O `cloudflared` e as rotas do túnel não são gerenciados por este repositório: mudanças
> de hostname são feitas no painel da Cloudflare.

## A rede compartilhada

O domínio `databases` cria a rede em `databases/modules/env_base`:

```hcl
resource "docker_network" "shared" {
  name   = "shared-network"
  driver = "bridge"
}
```

Os demais domínios só a leem, com `data "docker_network" "shared"`. Por isso
`databases` é sempre aplicado primeiro.
