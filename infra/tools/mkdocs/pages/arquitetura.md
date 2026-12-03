# Visão da arquitetura

O DocFlow é uma aplicação web com uma API em Python, workers que fazem o trabalho
pesado em segundo plano e provedores de IA em nuvem para transcrição e geração de
texto. Tudo roda em contêineres num servidor próprio.

```mermaid
flowchart LR
  User(["Usuário"])

  subgraph App["Aplicação"]
    Web["Web<br/>React"]
    API["API<br/>FastAPI"]
    Workers["Workers<br/>Celery · filas io, cpu, ai"]
  end

  subgraph Dados["Dados"]
    PG[("PostgreSQL")]
    Redis[("Redis")]
    S3[("Silo · S3")]
  end

  subgraph IA["IA em nuvem"]
    STT["Transcrição<br/>Deepgram"]
    LLM["Geração<br/>Gemini"]
  end

  User --> Web
  Web --> API
  Web -- "envio direto<br/>das mídias" --> S3
  API --> PG
  API -- "publica jobs" --> Redis
  Redis --> Workers
  Workers --> PG
  Workers --> S3
  Workers --> STT
  Workers --> LLM
```

## Componentes

| Componente | Papel | Onde está |
| :--- | :--- | :--- |
| **Web** | Interface para enviar mídias, editar transcrições, revisar e validar documentos | `apps/web` |
| **API** | Autenticação, regras de negócio, versões, auditoria e criação de jobs | `apps/server` |
| **Workers** | Validação e compressão de mídia, transcrição, geração e exportação de documentos | `apps/server` |
| **PostgreSQL** | Dados de todas as instituições, isolados por instituição no próprio banco | `infra/databases` |
| **Redis** | Fila de jobs dos workers e controle de taxa | `infra/databases` |
| **Silo** | Armazenamento S3 das mídias originais, das processadas e dos documentos exportados | `infra/databases` |
| **Provedores de IA** | Transcrição com falantes e extração de campos com evidência | Externos |

A API e os workers são o **mesmo código** rodando em processos diferentes. Os workers
se dividem em três filas, para que uma tarefa lenta não segure as outras:

- **`io`** — armazenamento e metadados;
- **`cpu`** — FFmpeg, compressão de vídeo e conversão para DOCX/PDF;
- **`ai`** — chamadas aos provedores de transcrição e de geração.

## Da gravação ao documento

```mermaid
sequenceDiagram
  autonumber
  actor U as Usuário
  participant W as Web
  participant A as API
  participant S as Silo
  participant K as Workers
  participant IA as IA em nuvem

  U->>W: Envia a gravação
  W->>A: Inicia o envio
  A-->>W: URLs assinadas das partes
  W->>S: Envia as partes direto ao armazenamento
  W->>A: Conclui o envio
  A->>K: Job de validação da mídia
  K->>S: Valida formato, duração e integridade
  U->>W: Pede a transcrição
  A->>K: Job de transcrição
  K->>IA: Transcrição com falantes
  U->>W: Pede a geração do documento
  A->>K: Job de geração
  K->>IA: Extração dos campos com evidência
  K->>A: Rascunho com campos preenchidos, pendentes e ambíguos
  U->>W: Revisa, valida e exporta
  A->>K: Job de exportação DOCX/PDF
  K->>S: Grava o arquivo exportado
```

Cada etapa demorada vira um **job** com status (na fila, processando, concluído,
falhou ou cancelado) e progresso, que a interface acompanha e que pode ser cancelado
ou reprocessado.

## Decisões que moldam o sistema

**Monolito modular.** Um único código para API e workers mantém as regras de negócio
num lugar só. As camadas são separadas e a dependência entre elas é verificada no CI.
[Backend](apps/server/README.md) explica a organização.

**Mídias não passam pela API.** Arquivos de até 10 GB vão do navegador direto para o
Silo, em partes, com URLs assinadas. A API só coordena.
[Upload multipart](apps/server/docs/upload-multipart.md) detalha o fluxo.

**IA atrás de interfaces.** O código de negócio conversa com `TranscriptionProvider` e
`LLMProvider`, nunca com o SDK de um fornecedor. Trocar de provedor ou usar respostas
simuladas nos testes muda só o adaptador.
[Provedores de IA](apps/server/docs/provedores-ia.md) compara as opções.

**Isolamento no banco.** Cada registro pertence a uma instituição, e o PostgreSQL
aplica esse isolamento com Row-Level Security — um erro na aplicação não expõe dados
de outra instituição. [Multi-tenancy](apps/server/docs/multi-tenancy.md) mostra como.

**Contrato como fonte da verdade.** O backend gera o `openapi.json`, e o frontend gera
dele o cliente tipado. Uma mudança incompatível na API quebra o build do frontend em
vez de quebrar em produção. Veja o [Contrato da API](contracts/docs/contrato-api.md).

## Em produção

Os contêineres rodam num servidor on-premise e são gerenciados por Terraform, com
segredos no Infisical. Só a web, a API e a API do armazenamento são públicas, por um
túnel da Cloudflare; ferramentas internas ficam acessíveis apenas pela VPN.

- [Infraestrutura](infra/README.md) — a organização do Terraform.
- [Catálogo de módulos](infra/docs/catalogo-modulos.md) — cada serviço e como é exposto.
- [Runbook de produção](docs/runbook-operacao.md) — deploy, rollback e incidentes.
