# Modelo de Domínio, Glossário e Diagrama ER (`apps/server/docs/modelo-dominio.md`)

Este documento define o modelo de domínio do **DocFlow**, incluindo o glossário da linguagem ubíqua, o Diagrama Entidade-Relacionamento (ER) das **14 entidades centrais**, os contratos de campos estruturados e as máquinas de estado de **`Document`**, **`Media`** e **`Job`**.

---

## 1. Glossário (Linguagem Ubíqua)

| Termo de Negócio | Entidade no Código | Definição no Domínio do DocFlow |
| :--- | :--- | :--- |
| **Instituição (Tenant)** | `Institution` | Escola, secretaria, órgão público ou ONG cadastrada na plataforma SaaS. Unidade raiz de isolamento de dados (`institution_id`, `RN-01`); controla o consentimento para processamento por IA (`RN-15`). |
| **Usuário** | `User` | Membro de uma instituição com perfil **`Administrador`** (`ADMIN`) ou **`Funcionário`** (`EMPLOYEE`). Pode estar `ACTIVE` (`Ativo`) ou `INACTIVE` (`Inativo`, `RN-04`). |
| **Mídia** | `Media` | Arquivo de vídeo ou áudio de uma reunião (até **10 GB** e **2h30** de duração, `RN-05`) armazenado no Silo (S3). Versões comprimidas geram um novo registro `Media` apontando para o arquivo original (`source_media_id`, `RN-18`). |
| **Job (Tarefa Assíncrona)** | `Job` | Execução em segundo plano processada pelos workers do Celery (`METADATA_EXTRACTION`, `VIDEO_COMPRESSION`, `TRANSCRIPTION`, `DOCUMENT_GENERATION`, `DOCUMENT_REVIEW`, `DOCUMENT_EXPORT`), com progresso (`0–100%`) e controle de falhas (`RF-09`). |
| **Transcrição** | `Transcript` | Resultado da conversão de uma `Media` em texto em português (`pt-BR`), contendo a lista de falantes e os trechos temporais (`RF-10`). |
| **Falante** | `Speaker` | Pessoa identificada na diarização da transcrição. Nasce com rótulo neutro (`"Falante 1"`, `"Falante 2"`, `RN-17`) e pode ser renomeada por um humano (ex.: `"Marina Carvalho"`), propagando o nome em todos os trechos (`RF-11`). |
| **Trecho de Transcrição** | `TranscriptSegment` | Segmento contínuo de fala dentro de uma `Transcript`, com tempo inicial (`start_ms`), tempo final (`end_ms`), falante (`speaker_id`), texto e índice de confiança (`0.0–1.0`, `RF-12`, `RF-14`). |
| **Edição de Transcrição** | `TranscriptEdit` | Registro imutável e sequencial de cada correção de texto, reatribuição/renomeação/mesclagem de falantes, com autor e diferenças; cada edição também grava um `AuditLog` (`BE-12`). |
| **Modelo de Documento** | `Template` | Estrutura padronizada de documento administrativo (`ATA`, `OFICIO`, `MEMORANDO`, `PRESTACAO_CONTAS`). Pode ser um **modelo padrão do sistema** (`is_system_default = true`, `RF-16`) ou **exclusivo de uma instituição** (`RF-15`). |
| **Versão do Modelo** | `TemplateVersion` | Fotografia imutável de um `Template` publicado, contendo o esquema tipado (texto, data ou lista), validações e corpo HTML/Jinja ou DOCX. Documentos gerados apontam sempre para uma `TemplateVersion` específica (`RN-12`). |
| **Documento** | `DocumentModel` | Documento administrativo da instituição, isolado por tenant e associado ao solicitante (`author_id`) e à versão do modelo usada. A edição de um aprovado cria uma versão atual em `DRAFT` (`RN-09`). |
| **Versão do Documento** | `DocumentVersionModel` | Snapshot imutável com título, seções, campos extraídos, estado no momento da criação, autor da alteração e metadados de restauração/regeneração. Edição, regeneração e restauração acrescentam versões; diff compara snapshots sem alterá-los (`RF-21`, `RF-26`). |
| **Evidência de Campo** | *(Valor em `DocumentVersion`)* | Vínculo entre um campo extraído pela IA e o(s) trecho(s) da transcrição (`transcript_segment_id`, `start_ms`, `end_ms`, citação) que comprovam a informação (`RF-20`, `RN-08`). |
| **Registro de Auditoria** | `AuditLog` | Evento imutável (*append-only*, `RN-11`) que registra quem fez o quê e quando na instituição (login, upload, geração, edição, aprovação, devolução, exportação, exclusão). |
| **Consumo / Cota** | `Usage` | Consolidação mensal do consumo da instituição (minutos de áudio transcritos, bytes armazenados no Silo e tokens de LLM consumidos) para controle de limites do plano (`RN-16`; compressão de vídeo é ilimitada e não consome cota, `RN-18`). |

---

## 2. Visão Geral dos Relacionamentos e Diagrama ER

Abaixo está o **mapa macro** de como as 14 entidades se conectam. Para visualizar todas as colunas, tipos e chaves de cada tabela em diagramas menores (divididos por contexto), acesse:

👉 **[Diagramas Entidade-Relacionamento Detalhados (`docs/diagrama-er.md`)](./diagrama-er.md)**

```mermaid
flowchart TB
  subgraph Tenant["1. Identidade, Governança e Consumo"]
    INST["Institution (Tenant)"]
    USR["User (Admin / Funcionário)"]
    AUD["AuditLog (Append-only)"]
    USG["Usage (Cotas mensais)"]
  end

  subgraph MediaTrans["2. Mídia, Jobs e Transcrição"]
    MED["Media (Vídeo/Áudio até 10 GB / 2h30)"]
    JOB["Job (Filas Celery: io, cpu, ai)"]
    TRN["Transcript (pt-BR)"]
    SPK["Speaker (Falante 1, 2...)"]
    SEG["TranscriptSegment (Trecho + Timestamp)"]
    TED["TranscriptEdit (Histórico imutável)"]
  end

  subgraph Docs["3. Modelos e Documentos"]
    TPL["Template"]
    TPV["TemplateVersion (Imutável)"]
    DOC["Document (Rascunho -> Validação -> Aprovado)"]
    DCV["DocumentVersion (Campos + Evidências + DOCX/PDF)"]
  end

  INST --> USR & MED & TPL & DOC & JOB & AUD & USG
  USR -->|envia| MED
  USR -->|solicita e valida| DOC
  MED -->|gera| TRN
  MED -->|processada por| JOB
  TRN --> SPK & SEG
  SPK --> SEG
  TRN --> TED
  USR -->|edita| TED
  TPL --> TPV
  TPV -->|estrutura| DOC
  TRN -.->|embasa evidências| DOC
  DOC --> DCV
```

---

## 3. Estruturas JSONB Importantes (Campos e Evidências)

### 3.1. Esquema de Campos do Modelo (`TemplateVersion.fields_schema`)
Cada campo possui `key`, `label`, `type` (`text`, `date` ou `list`), `required`, descrição opcional e regras `validation` próprias do tipo. Por exemplo:

```json
[
  {
    "key": "data_reuniao",
    "label": "Data da Reunião",
    "type": "date",
    "required": true,
    "description": "Data em que a reunião ocorreu",
    "validation": { "min_date": "2020-01-01", "max_date": "2030-12-31" }
  },
  {
    "key": "participantes",
    "label": "Lista de Participantes",
    "type": "list",
    "required": true,
    "description": "Nomes e cargos dos presentes identificados na reunião",
    "validation": { "min_items": 1 }
  },
  {
    "key": "deliberacoes",
    "label": "Deliberações e Encaminhamentos",
    "type": "text",
    "required": true,
    "description": "Decisões tomadas, responsável e prazo acordado"
  }
]
```

### 3.2. Campos Extraídos com Evidência (`DocumentVersion.extracted_fields`)
Garante o cumprimento de `RF-19`, `RF-20` e `RN-08` (a IA nunca inventa valores; tudo que é preenchido aponta para o trecho da transcrição):

```json
{
  "data_reuniao": {
    "value": "2026-11-10",
    "status": "FILLED",
    "confidence": 0.98,
    "evidences": [
      {
        "transcript_id": "8f14e45f-ceea-467f-a8f1-...",
        "segment_id": "3c91a110-12b4-4e89-9a01-...",
        "start_ms": 12400,
        "end_ms": 18900,
        "quote": "Damos início à reunião ordinária do conselho hoje, dia 10 de novembro de 2026."
      }
    ]
  },
  "numero_processo_sei": {
    "value": null,
    "status": "PENDING",
    "confidence": 0.0,
    "evidences": [],
    "missing_reason": "O número do processo administrativo não foi mencionado na gravação."
  }
}
```
> **Regra de Domínio (`RN-08`):** Enquanto existir qualquer campo com `required == true` no `TemplateVersion` cujo `status` em `DocumentVersion.extracted_fields` seja `"PENDING"` ou `"AMBIGUOUS"`, a transição do `Document` para `APPROVED` é bloqueada pelo domínio.

### 3.2. Publicação e modelos padrão

Cada publicação cria uma `TemplateVersion` numerada e imutável; edições seguintes geram uma nova versão, sem sobrescrever o conteúdo publicado. O modelo atual aponta para a versão publicada mais recente. Desativar ou excluir via API é uma desativação lógica, preservando versões e referências. A instalação inicial inclui os modelos padrão de ata, ofício, memorando e prestação de contas, disponíveis para leitura em todas as instituições e protegidos contra alterações institucionais.

O corpo pode ser HTML com sintaxe Jinja validada na publicação ou um arquivo DOCX em Base64, limitado a 10 MiB e validado como pacote Office Open XML.

---

## 4. Máquinas de Estado

### 4.1. Máquina de Estados de `Document` (`RF-24`, `RF-25`, `RN-06` a `RN-10`)

```mermaid
stateDiagram-v2
  [*] --> DRAFT : Criado ou gerado pela IA (RN-06)

  DRAFT --> DRAFT : Edição de texto ou regeneração de seção (nova DocumentVersion)
  DRAFT --> IN_VALIDATION : Solicitante envia para validação (RF-25)

  IN_VALIDATION --> APPROVED : Solicitante aprova sem campos obrigatórios pendentes (RN-07, RN-08)
  IN_VALIDATION --> RETURNED : Solicitante devolve com justificativa (RN-10)

  RETURNED --> DRAFT : Solicitante edita documento devolvido
  RETURNED --> IN_VALIDATION : Reenvia após ajustes

  APPROVED --> DRAFT : Edição de aprovado cria nova DocumentVersion em Rascunho (RN-09)
```

### 4.2. Máquina de Estados de `Media` (`RF-05` a `RF-08`, `RN-05`, `RN-14`)

```mermaid
stateDiagram-v2
  [*] --> UPLOADING : Inicia upload multipart (valida <= 10 GB e <= 2h30)

  UPLOADING --> PROCESSING : Conclui envio das partes de 50 MB no Silo
  UPLOADING --> ABORTED : Cancelado pelo usuário ou expirado após 24h

  PROCESSING --> READY : Worker ffprobe valida integridade, áudio e duração <= 2h30 (WK-02)
  PROCESSING --> FAILED : Arquivo corrompido, sem áudio ou duração > 2h30

  READY --> DELETED : Excluída pelo usuário (RF-07) ou política de retenção (RN-14)
```

### 4.3. Máquina de Estados de `Job` (`RF-09`, `RNF-04`, `WK-01`)

```mermaid
stateDiagram-v2
  [*] --> QUEUED : Job criado no banco e publicado no Redis

  QUEUED --> PROCESSING : Worker Celery assume a execução
  QUEUED --> CANCELED : Cancelado pelo usuário antes de iniciar

  PROCESSING --> PROCESSING : Atualiza progresso de 0 a 100 por cento
  PROCESSING --> COMPLETED : Tarefa finalizada com sucesso
  PROCESSING --> QUEUED : Falha transitória (reenfileirado com backoff)
  PROCESSING --> FAILED : Erro definitivo ou limite de tentativas atingido
  PROCESSING --> CANCELED : Cancelado pelo usuário (revoga task e limpa temporários)

  FAILED --> QUEUED : Reprocessamento manual solicitado pelo usuário (RF-09)
```
