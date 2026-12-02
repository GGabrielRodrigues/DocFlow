# DocFlow Server (`apps/server`)

Backend do **DocFlow** em **Python 3.12+**, estruturado como um **Monolito Modular** que reúne a **API HTTP (FastAPI)** e os **Workers assíncronos (Celery)** no mesmo código-base.

> **Documentação Técnica do Módulo (`apps/server/docs/`):**
> - [`docs/modelo-dominio.md`](./docs/modelo-dominio.md) — Glossário da linguagem ubíqua, invariantes de domínio e máquinas de estado (`Document`, `Media`, `Job`).
> - [`docs/diagrama-er.md`](./docs/diagrama-er.md) — Diagramas Entidade-Relacionamento (ER) detalhados por contexto.
> - [`docs/multi-tenancy.md`](./docs/multi-tenancy.md) — Estratégia de isolamento multi-tenant (`institution_id` + PostgreSQL RLS + prefixos no Silo/S3).
> - [`docs/upload-multipart.md`](./docs/upload-multipart.md) — Estratégia de upload multipart de até 10 GB / 2h30 direto no Silo via Cloudflare Tunnel.
> - [`docs/provedores-ia.md`](./docs/provedores-ia.md) — Interfaces `TranscriptionProvider` e `LLMProvider`, comparativo e plano de troca.

---

## 1. Por que Monolito Modular com API e Workers Juntos?

### Um único código-base, dividido por domínio (não microsserviços)
Em vez de separar o sistema em vários microsserviços (o que exigiria duplicar modelos de dados, autenticação e configurações de rede), todo o backend vive em `apps/server`, organizado em módulos independentes por contexto de negócio:

- `identity`: instituições (multi-tenant), usuários, autenticação e RBAC (`Administrador` e `Funcionário`)
- `media`: upload multipart no S3/Silo, extração de metadados (`ffprobe`) e compressão de vídeo (`ffmpeg`)
- `transcription`: pipeline de transcrição em português com diarização de falantes (`TranscriptionProvider`)
- `templates`: catálogo e versionamento de modelos de documentos institucionais
- `documents`: edição versionada, regeneração de seção por `LLMProvider`, histórico, diff e restauração; geração inicial e revisão seguem em outros itens do backlog
- `audit`: trilha de auditoria imutável (*append-only*)
- `shared`: configurações (`pydantic-settings`), conexão com banco (SQLAlchemy 2 + Alembic), Celery, segurança e utilitários transversais

### Camadas internas de cada módulo
Cada módulo segue uma divisão limpa de responsabilidades:
1. **`domain/`**: entidades, objetos de valor, interfaces (portas) e regras de negócio puras (testadas com TDD e sem depender de banco ou frameworks).
2. **`application/`**: casos de uso que orquestram o domínio, o banco e o disparo de jobs assíncronos.
3. **`infrastructure/`**: implementações concretas (repositórios SQLAlchemy, clientes S3/Silo, adaptadores de IA em nuvem, tasks do Celery).
4. **`api/`**: rotas FastAPI, schemas Pydantic de entrada/saída e dependências de autorização.

> **Regra de ouro:** um módulo não acessa diretamente as tabelas ou a infraestrutura interna de outro módulo, e `domain` nunca importa de `infrastructure` ou `api` (validado via `import-linter`).

---

## 2. Mesmo Código, Processos Separados em Execução

Embora a **API** e os **Workers** compartilhem o mesmo repositório, pacotes e modelos de domínio, eles **nunca disputam recursos no mesmo processo** em produção:

```mermaid
flowchart TD
  Code["Código-base Único (apps/server)\nImagem Docker única"]

  Code --> API["Contêiner API (FastAPI / Uvicorn)\nResponde requisições HTTP/REST rapidamente"]
  Code --> WIO["Contêiner Worker I/O (Celery - fila: io)\nUploads, S3/Silo, e-mails, metadados leves"]
  Code --> WCPU["Contêiner Worker CPU (Celery - fila: cpu)\nFFmpeg (compressão/áudio) e LibreOffice (DOCX/PDF)"]
  Code --> WAI["Contêiner Worker IA (Celery - fila: ai)\nTranscrição com diarização e geração/revisão via LLM"]
```

- **A API HTTP continua sempre leve e rápida:** quando o usuário pede para comprimir um vídeo, transcrever uma reunião ou gerar uma ata, a API apenas registra o `Job` no PostgreSQL, publica a tarefa no Redis e devolve a resposta imediatamente.
- **Os Workers fazem o trabalho pesado em segundo plano:** consomem as filas do Redis (`io`, `cpu`, `ai`), atualizam o progresso do `Job` no banco e salvam os resultados no Silo (S3) e no PostgreSQL, com limites de CPU/memória isolados no Docker Compose.

## 3. Estrutura inicial da API

```bash
poetry install
poetry run docflow-api   # sem variáveis, usa SQLite local e storage em memória
```

Com `DOCFLOW_DEBUG=true`, a documentação interativa fica disponível em
`http://127.0.0.1:8000/docs`.

- Banco e migrações:
  - `poetry run alembic upgrade head`: aplica as migrações.
  - `poetry run alembic downgrade -1`: reverte a última migração.
  - `poetry run alembic revision --autogenerate -m "descricao"`: cria uma migração após alterar os modelos.

- Workers Celery:
  - `celery -A docflow.worker worker -Q io`: inicia worker para a fila `io` (S3/upload, e-mails, I/O leves).
  - `celery -A docflow.worker worker -Q cpu`: inicia worker para a fila `cpu` (processamento de CPU e conversão de documentos).
  - `celery -A docflow.worker worker -Q ai`: inicia worker para a fila `ai` (normalização FFmpeg e transcrição).
  - `docflow-worker`: alias do entrypoint CLI configurado em `pyproject.toml`.
  - `Dockerfile` produz a imagem Python 3.12 do backend e instala `ffmpeg`/`ffprobe` para mídia e LibreOffice Writer para exportação DOCX/PDF.
  - O worker da fila `io` requer o executável `ffprobe` disponível no `PATH` para validar mídias.
  - O worker da fila `ai` requer o executável `ffmpeg` disponível no `PATH`. O pipeline lê a mídia da URL S3 assinada,
    grava somente o áudio FLAC mono/16 kHz em disco temporário e o remove após a transcrição. O provedor recebe
    esse arquivo em streaming; vídeos de até 10 GB não são carregados na memória do worker.
  - `DOCFLOW_FFMPEG_BINARY` e `DOCFLOW_FFMPEG_TIMEOUT_SECONDS` configuram o executável e o limite de tempo
    (padrão: 4 horas). `DOCFLOW_TRANSCRIPTION_PROVIDER` seleciona `deepgram` ou `fake`.
  - Para Deepgram não é necessário dividir o áudio: o limite de mídia de 150 minutos produz no máximo
    cerca de 288 MB em PCM mono/16 kHz, bem abaixo do limite de 2 GB do provedor; o FLAC normalmente é menor.

- `src/docflow/main.py`: criação da aplicação e entrypoint do Uvicorn.
- `src/docflow/api/router.py`: composição dos routers HTTP da aplicação.
- `src/docflow/api/routers/`: routers HTTP e seus schemas de entrada/saída.
- `src/docflow/application/`: casos de uso e orquestração.
- `src/docflow/domain/`: tipos e regras puras do domínio.
- `src/docflow/infra/`: integrações e implementações técnicas.
- `src/docflow/core/`: configuração e middleware compartilhados.

Os endpoints `/health` e `/ready` já estão registrados. O endpoint de readiness
retorna `503` até que PostgreSQL, Redis e Silo sejam integrados; isso evita
reportar uma aplicação operacional quando suas dependências ainda não existem.
Novos módulos de negócio devem seguir essas camadas somente quando houver
comportamento implementado, evitando pastas vazias e camadas artificiais.

### Documentos versionados

- `POST` e `GET /api/v1/documents`: criação inicial em Rascunho e listagem.
- `PATCH /api/v1/documents/{id}`: edição com `expected_version_number`; cada alteração cria um snapshot novo.
- `POST /api/v1/documents/{id}/review`: revisão automática de uma versão, com sugestões estruturadas de inconsistências, ortografia e divergências do modelo; exige consentimento institucional e não altera o documento.
- `POST /api/v1/documents/{id}/exports`: solicita exportação assíncrona de uma versão em DOCX ou PDF; `GET /api/v1/documents/{id}/exports/{job_id}` consulta o job e disponibiliza URL assinada por 15 minutos após a conclusão.
- `POST /api/v1/documents/{id}/sections/{section_key}/regenerate`: regeneração estruturada de uma seção.
- `GET /api/v1/documents/{id}/versions` e `GET /api/v1/documents/{id}/versions/{version_number}`: histórico.
- `GET /api/v1/documents/{id}/diff?from_version=1&to_version=2`: comparação de título e seções.
- `POST /api/v1/documents/{id}/restore`: restaura o conteúdo como uma nova versão em Rascunho.

Versões históricas são append-only. A edição de um documento aprovado cria outro
snapshot em Rascunho; documentos em validação não podem ser editados. A regeneração
usa Gemini 2.5 Flash por padrão e só envia conteúdo ao provedor após um administrador
habilitar o consentimento em `PATCH /api/v1/institutions/ai-processing-consent`.
As exportações são executadas na fila `cpu`, armazenadas no bucket `documents` (configurável
por `S3_BUCKET_DOCUMENTS`/`DOCFLOW_STORAGE_BUCKET_DOCUMENTS`) e registradas na auditoria.
Consulte [`docs/provedores-ia.md`](./docs/provedores-ia.md) para as variáveis de
configuração, limites e contabilização de tokens.

Cada requisição HTTP também gera um log JSON com `request_id`, método, caminho,
status e duração. O nível pode ser configurado com `DOCFLOW_LOG_LEVEL`.

### Rodando com a stack local (Postgres, Redis, Silo e Mailpit)

Na raiz do monorepo:

```bash
make up          # sobe Postgres, Redis, Silo (com buckets e usuário da aplicação) e Mailpit
make api-dev     # aplica as migrações e inicia a API em http://localhost:8000
make worker-dev  # worker Celery (filas io, cpu e ai); requer ffprobe e LibreOffice no PATH
make web-dev     # front em http://localhost:8443
```

Os alvos exportam o `.env` da raiz. A API aceita os mesmos nomes usados lá e no
Terraform, com ou sem o prefixo `DOCFLOW_`:

| Variável (`.env`/Terraform) | Equivalente com prefixo | Uso |
|---|---|---|
| `DATABASE_URL` | `DOCFLOW_DATABASE_URL` | Banco (padrão: SQLite local) |
| `REDIS_URL` | `DOCFLOW_REDIS_URL` | Sessões, rate limit e broker do Celery |
| `S3_INTERNAL_URL` | `DOCFLOW_STORAGE_ENDPOINT` | Silo pela rede interna (chamadas da API e do worker) |
| `S3_PUBLIC_ENDPOINT` | `DOCFLOW_STORAGE_PUBLIC_ENDPOINT` | Silo como o navegador enxerga; usado nas URLs assinadas |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | `DOCFLOW_STORAGE_ACCESS_KEY` / `DOCFLOW_STORAGE_SECRET_KEY` | Credenciais da aplicação no Silo |
| `CORS_ALLOWED_ORIGINS` | `DOCFLOW_CORS_ALLOWED_ORIGINS` | Origens do front autorizadas (ver abaixo) |
| `MAX_REQUEST_BODY_BYTES` | `DOCFLOW_MAX_REQUEST_BODY_BYTES` | Tamanho máximo do corpo HTTP (padrão: 16 MiB) |
| `WEB_BASE_URL` | `DOCFLOW_WEB_BASE_URL` | Endereço do front nos links de e-mail (padrão `http://localhost:8443`) |

O `alembic upgrade head` usa a mesma `DATABASE_URL` da aplicação. A imagem Docker
(`apps/server/Dockerfile`) aplica as migrações antes de subir a API.

### CORS

O front (`apps/web`) e a API rodam em origens diferentes — em desenvolvimento o Vite
usa `http://localhost:8443` e a API `http://localhost:8000`; em produção cada um tem
seu domínio. As origens autorizadas vêm de `CORS_ALLOWED_ORIGINS` (ou
`DOCFLOW_CORS_ALLOWED_ORIGINS`), separadas por vírgula:

```bash
CORS_ALLOWED_ORIGINS="https://app.exemplo.org,http://localhost:8443"
```

- Padrão (sem a variável): `http://localhost:8443` e `http://127.0.0.1:8443`.
- Apenas origens HTTP(S) explícitas são aceitas; wildcard, credenciais, caminhos, query strings e fragmentos são recusados.
- Credenciais (cookies) não são aceitas; o front envia o token em `Authorization: Bearer`.
- Os cabeçalhos `X-Request-ID`, `Retry-After` e `Content-Disposition` ficam legíveis no front.
- Erros não tratados viram `500` no formato RFC 9457 com `request_id`, também com os
  cabeçalhos CORS (o navegador consegue exibir a mensagem).
- Uploads e downloads por URL assinada vão direto ao Silo e dependem do CORS do bucket
  (`MINIO_API_CORS_ALLOW_ORIGIN`), que precisa expor o cabeçalho `ETag`.

### Proteções da API

- Corpos maiores que `MAX_REQUEST_BODY_BYTES` são rejeitados com `413` em formato RFC 9457,
  inclusive quando enviados em streaming; uploads de mídia continuam diretos ao Silo.
- As respostas incluem `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` e
  `Permissions-Policy`; HSTS é adicionado quando a requisição é reconhecida como HTTPS.
- Os modelos de entrada rejeitam campos desconhecidos e validam tipos e limites antes de
  executar os handlers.
- O workflow `server-quality` executa `pip-audit` para dependências e Bandit para achados
  de severidade média ou alta.
