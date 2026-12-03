# Stack tecnológica

As tecnologias que compõem o DocFlow e o papel de cada uma. Leia para se situar antes
de contribuir ou ao avaliar uma dependência nova. As versões exatas estão no
`package.json` da web e no `pyproject.toml` do backend.

## Visão geral

```mermaid
flowchart LR
  U["Navegador"]

  subgraph Web["Frontend — apps/web"]
    R["React 19 + TypeScript + Vite"]
  end

  subgraph Server["Backend — apps/server"]
    API["FastAPI"]
    WK["Workers Celery<br/>filas io, cpu e ai"]
    FF["FFmpeg e LibreOffice"]
  end

  subgraph Data["Dados"]
    PG[("PostgreSQL 16")]
    RD[("Redis")]
    SL[("Silo — S3")]
  end

  subgraph IA["IA em nuvem"]
    STT["Deepgram<br/>transcrição"]
    LLM["Gemini<br/>geração"]
  end

  U --> R
  R -->|REST e SSE| API
  R -->|upload direto| SL
  API --> PG & RD
  API -->|URLs assinadas| SL
  RD --> WK
  WK --> PG & SL & FF
  WK --> STT & LLM
```

## Frontend

| Tecnologia | Papel |
| :--- | :--- |
| React 19 + TypeScript 5.7 | Interface |
| Vite 8 | Servidor de desenvolvimento e build |
| Tailwind CSS v4 | Estilos, pelo plugin `@tailwindcss/vite` |
| Vitest + Testing Library | Testes de unidade e de componentes |
| Playwright | Testes de ponta a ponta (`npm run test:e2e`) |
| oxlint e oxfmt | Lint e formatação |

> [!NOTE]
> As únicas dependências de produção são `react` e `react-dom`. Roteamento, cache de
> requisições e cliente HTTP são implementações próprias em `src/lib` — não há React
> Router nem TanStack Query. Os tipos da API são gerados do `contracts/openapi.json` por
> um script do projeto. Veja [Arquitetura do frontend](../apps/web/docs/arquitetura-frontend.md).

## Backend e workers

Um monolito modular em Python: a API e os workers compartilham o código e rodam em
contêineres separados. Veja [Backend](../apps/server/README.md).

| Tecnologia | Papel |
| :--- | :--- |
| Python 3.12+ e Poetry | Linguagem e gerenciador de dependências |
| FastAPI + Pydantic | API HTTP, validação e geração do OpenAPI |
| SQLAlchemy 2 + Alembic | Acesso ao banco e migrações |
| Celery | Tarefas em segundo plano, nas filas `io`, `cpu` e `ai` |
| FFmpeg e `ffprobe` | Validação, compressão e extração de áudio, sem carregar o arquivo na memória |
| Jinja2, `python-docx` e LibreOffice | Montagem dos documentos a partir dos modelos e conversão para DOCX e PDF |
| Cliente `minio` | Acesso ao Silo pela API S3 |
| `google-genai` e `httpx` | Chamadas ao Gemini e ao Deepgram |
| Pytest, Hypothesis e Testcontainers | Testes, incluindo testes baseados em propriedades |
| Ruff, Mypy e import-linter | Lint, tipos e a regra de que o domínio não importa as outras camadas |
| pip-audit e Bandit | Vulnerabilidades nas dependências e no código |

## Dados e armazenamento

| Tecnologia | Papel |
| :--- | :--- |
| PostgreSQL 16 | Banco principal, com isolamento por instituição via RLS, busca textual (`tsvector`) e tabelas só de inserção para auditoria e versões |
| Redis 7 | Fila do Celery, sessões e limites de taxa |
| Silo | Armazenamento compatível com S3, derivado do MinIO, para mídias e documentos exportados; recebe os envios direto do navegador por URLs assinadas |

## IA

A transcrição e a geração usam provedores em nuvem — Deepgram e Gemini —, mas o
domínio só conhece as interfaces `TranscriptionProvider` e `LLMProvider`. Trocar de
provedor, ou usar os *fakes* nos testes, muda só o adaptador. Veja
[Provedores de IA](../apps/server/docs/provedores-ia.md).

## Infraestrutura

Tudo roda num servidor próprio, em contêineres. Veja [Infraestrutura](../infra/README.md).

| Tecnologia | Papel |
| :--- | :--- |
| Docker | Execução dos serviços, na rede interna `shared-network` |
| Terraform + HCP Terraform | Infraestrutura como código, com o estado remoto |
| Infisical | Segredos e configuração, lidos pelo Terraform |
| Cloudflare Tunnel | DNS, HTTPS e acesso público sem abrir portas |
| Tailscale | Acesso privado ao servidor e às ferramentas |
| Grafana, Loki, Alloy e Prometheus | Logs, métricas e alertas |
| GitHub Actions | Testes, verificações, publicação das imagens e deploy |
