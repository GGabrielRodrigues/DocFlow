# Backend

O backend do DocFlow (`apps/server`): uma API em FastAPI e workers em Celery que
compartilham o mesmo código Python. Este documento explica a organização, como rodar
localmente e a configuração principal. Para as decisões de cada área, veja a
documentação do módulo:

- [Modelo de domínio](docs/modelo-dominio.md) — glossário, regras e estados.
- [Diagramas entidade-relacionamento](docs/diagrama-er.md) — as tabelas por contexto.
- [Multi-tenancy](docs/multi-tenancy.md) — o isolamento entre instituições.
- [Upload de mídias grandes](docs/upload-multipart.md) — o envio de até 10 GB.
- [Provedores de IA](docs/provedores-ia.md) — transcrição, geração e troca de provedor.

## Um monolito modular

Todo o backend vive num só código, em vez de microsserviços: modelos, autenticação e
configuração não precisam ser duplicados. O código é dividido em camadas:

| Camada | Pasta | O que tem |
| :--- | :--- | :--- |
| Domínio | `src/docflow/domain/` | Entidades, regras de negócio puras e as interfaces (portas) dos serviços externos |
| Aplicação | `src/docflow/application/` | Casos de uso que orquestram domínio, banco e jobs |
| API | `src/docflow/api/` | Rotas FastAPI, schemas de entrada e saída e autorização |
| Infraestrutura | `src/docflow/infra/` | Banco (SQLAlchemy), Silo, e-mail e adaptadores de IA |
| Tarefas | `src/docflow/tasks/` | Tarefas do Celery: mídia, transcrição, geração, exportação e rotinas agendadas |
| Núcleo | `src/docflow/core/` | Configuração, Celery, middleware e métricas |

> [!IMPORTANT]
> O domínio não importa nenhuma outra camada (`api`, `application`, `core`, `infra`).
> O CI verifica isso com `lint-imports`, e uma violação reprova o pull request.

Os arquivos dentro de cada camada seguem as áreas do produto — `media.py`,
`documents.py`, `templates.py`, `audit.py` e assim por diante.

## Mesmo código, processos separados

Em produção, a mesma imagem Docker roda em quatro contêineres. Só o worker da fila
`cpu` tem limite de memória (2 GB) e de CPU, para o FFmpeg não derrubar o servidor:

```mermaid
flowchart TD
  Code["Imagem única<br/>apps/server"]
  Code --> API["docflow-api<br/>FastAPI · responde às requisições"]
  Code --> WIO["docflow-worker-io<br/>fila io · validação de mídia, e-mails, rotinas"]
  Code --> WCPU["docflow-worker-cpu<br/>fila cpu · compressão de vídeo e exportação DOCX/PDF"]
  Code --> WAI["docflow-worker-ai<br/>fila ai · transcrição e geração de documentos"]
```

Quando o usuário pede algo demorado — comprimir um vídeo, transcrever, gerar um
documento —, a API registra um job no banco, publica a tarefa no Redis e responde na
hora. O worker da fila certa executa, atualiza o progresso do job e grava o resultado
no banco e no Silo.

## Rodando localmente

O jeito mais simples é pela raiz do monorepo, com os serviços de apoio em Docker:

```bash
make up          # Postgres, Redis, Silo (com buckets e usuário) e Mailpit
make api-dev     # aplica as migrações e inicia a API em http://localhost:8000
make worker-dev  # worker Celery das filas io, cpu e ai
make web-dev     # frontend em http://localhost:8443
```

O [Guia de desenvolvimento local](../../docs/guia-desenvolvimento-local.md) cobre o
setup completo. Para rodar só o backend, sem nenhum serviço:

```bash
poetry install
poetry run docflow-api   # sem variáveis: SQLite local e armazenamento em memória
```

Com `DOCFLOW_DEBUG=true`, a documentação interativa da API fica em
`http://127.0.0.1:8000/docs`.

### Migrações

```bash
poetry run alembic upgrade head                              # aplica
poetry run alembic downgrade -1                              # desfaz a última
poetry run alembic revision --autogenerate -m "descricao"    # cria após mudar os modelos
```

A imagem Docker aplica as migrações antes de subir a API.

> [!WARNING]
> Nunca renomeie nem reescreva uma migração que já está na `main`: o deploy grava o
> identificador dela no banco de produção.

### Workers

```bash
poetry run celery -A docflow.worker worker -Q io    # validação de mídia, e-mails, rotinas
poetry run celery -A docflow.worker worker -Q cpu   # compressão e exportação DOCX/PDF
poetry run celery -A docflow.worker worker -Q ai    # transcrição e geração
poetry run celery -A docflow.worker beat            # rotinas agendadas (retenção, limpeza)
```

Cada fila precisa de programas externos no `PATH` — a imagem Docker já os instala:

| Fila | Precisa de | Para |
| :--- | :--- | :--- |
| `io` | `ffprobe` | Validar a integridade e a duração das mídias |
| `cpu` | `ffmpeg` e LibreOffice Writer | Comprimir vídeos e converter documentos para DOCX/PDF |
| `ai` | `ffmpeg` | Extrair o áudio antes da transcrição |

Para transcrever, o worker lê a mídia pela URL assinada do Silo, grava só o áudio em
FLAC mono 16 kHz num arquivo temporário e o envia ao provedor em streaming. Um vídeo
de 10 GB nunca é carregado na memória. `DOCFLOW_FFMPEG_BINARY` e
`DOCFLOW_FFMPEG_TIMEOUT_SECONDS` (padrão: 4 horas) configuram o FFmpeg.

## Configuração

A API lê os mesmos nomes do `.env` da raiz e do Terraform, listados abaixo. Cada um
também tem um nome alternativo com prefixo `DOCFLOW_`, definido em
[`core/config.py`](src/docflow/core/config.py):

| Variável | Uso |
| :--- | :--- |
| `DATABASE_URL` | Banco de dados (padrão: SQLite local) |
| `REDIS_URL` | Sessões, controle de taxa e fila do Celery |
| `S3_INTERNAL_URL` | Silo pela rede interna, para a API e os workers |
| `S3_PUBLIC_ENDPOINT` | Silo como o navegador o vê, usado nas URLs assinadas |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | Credenciais da aplicação no Silo |
| `S3_BUCKET_DOCUMENTS` | Bucket dos documentos exportados (padrão: `documents`) |
| `CORS_ALLOWED_ORIGINS` | Origens do frontend autorizadas, separadas por vírgula |
| `MAX_REQUEST_BODY_BYTES` | Tamanho máximo do corpo de uma requisição (padrão: 16 MiB) |
| `WEB_BASE_URL` | Endereço do frontend nos links dos e-mails (padrão: `http://localhost:8443`) |
| `DOCFLOW_LOG_LEVEL` | Nível dos logs |

As variáveis de IA estão em [Provedores de IA](docs/provedores-ia.md#trocar-de-provedor).

### CORS

O frontend e a API ficam em origens diferentes — em desenvolvimento,
`http://localhost:8443` e `http://localhost:8000`. As origens autorizadas vêm de
`CORS_ALLOWED_ORIGINS`:

```bash
CORS_ALLOWED_ORIGINS="https://app.exemplo.org,http://localhost:8443"
```

- Sem a variável, valem `http://localhost:8443` e `http://127.0.0.1:8443`.
- Só origens HTTP(S) explícitas são aceitas: curingas, caminhos, query strings e
  fragmentos são recusados.
- Não há cookies: o frontend envia o token no cabeçalho `Authorization: Bearer`.
- O frontend consegue ler `X-Request-ID`, `Retry-After` e `Content-Disposition`.
- Envios e downloads por URL assinada vão direto ao Silo e dependem do CORS dele, não
  deste (veja [Upload de mídias grandes](docs/upload-multipart.md#cors-no-silo)).

## Saúde e observabilidade

- `GET /health` responde se o processo está no ar.
- `GET /ready` lista o estado do PostgreSQL, do Redis e do Silo.

> [!WARNING]
> As verificações do `/ready` ainda não foram implementadas: as três dependências
> aparecem como `not_configured` e a rota sempre responde `503`. Não use essa rota como
> health check de contêiner ou de balanceador até isso mudar.
- Cada requisição gera um log em JSON com `request_id`, método, caminho, status e
  duração. Erros não tratados viram `500` no formato Problem Details (RFC 9457), com o
  `request_id`.

## Proteções da API

- Corpos maiores que `MAX_REQUEST_BODY_BYTES` recebem `413`, inclusive em streaming.
- As respostas trazem `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` e
  `Permissions-Policy`; o HSTS entra quando a requisição chega por HTTPS.
- Os schemas de entrada recusam campos desconhecidos e validam tipos e limites antes de
  chegar ao código da rota.
- O CI roda `pip-audit` nas dependências e o Bandit no código, reprovando achados de
  severidade média ou alta.

Os endpoints estão descritos no [Contrato da API](../../contracts/docs/contrato-api.md).
