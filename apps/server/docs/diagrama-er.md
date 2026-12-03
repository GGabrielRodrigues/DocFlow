# Diagramas entidade-relacionamento

As tabelas do banco do DocFlow, divididas em três contextos para caber na tela. Os
conceitos e as regras de estado estão no [Modelo de domínio](modelo-dominio.md); a
fonte da verdade das colunas é
[`infra/database/models.py`](../src/docflow/infra/database/models.py).

Todos os IDs são UUIDs. Toda tabela com `institution_id` é isolada por instituição
(veja [Multi-tenancy](multi-tenancy.md)); as exceções são `institutions`,
`media_shares` e as tabelas de modelos, em que `institution_id` vazio indica um modelo
padrão do sistema.

> [!NOTE]
> As tabelas `audit_logs`, `transcript_edits`, `template_versions` e
> `document_versions` só aceitam inserção: triggers no PostgreSQL recusam `UPDATE` e
> `DELETE`.

## Identidade, auditoria e consumo

```mermaid
erDiagram
  INSTITUTIONS ||--o{ USERS : "possui"
  INSTITUTIONS ||--o{ AUDIT_LOGS : "registra"
  INSTITUTIONS ||--o{ USAGE_RECORDS : "consome"
  INSTITUTIONS ||--o{ QUOTA_ALERTS : "recebe"

  INSTITUTIONS {
    uuid id PK
    string name
    string institution_type
    string cnpj
    string email
    string phone
    string address
    boolean ai_processing_enabled "consentimento para IA"
    boolean allow_author_self_approval
    int quota_transcription_minutes "vazio = sem limite"
    bigint quota_llm_tokens
    bigint quota_storage_bytes
    int retention_days "prazo de retenção das mídias"
    timestamp created_at
  }

  USERS {
    uuid id PK
    uuid institution_id FK
    string name
    string email "único por instituição"
    string password_hash
    string role "ADMIN | EMPLOYEE"
    string status "ACTIVE | INACTIVE"
    timestamp anonymized_at "LGPD"
    timestamp created_at
  }

  AUDIT_LOGS {
    uuid id PK
    uuid institution_id FK
    uuid user_id "vazio em falha de login"
    string action "ex.: media.deleted"
    string resource_type
    string resource_id
    json details
    string ip_address
    timestamp created_at
  }

  USAGE_RECORDS {
    uuid id PK
    uuid institution_id FK
    string metric "TRANSCRIPTION_SECONDS | LLM_TOKENS | STORAGE_BYTES"
    bigint quantity "negativo ao liberar espaço"
    string source_type
    uuid source_id
    string idempotency_key "único por instituição"
    timestamp created_at
  }

  QUOTA_ALERTS {
    uuid id PK
    uuid institution_id FK
    string metric
    string period "AAAA-MM"
    int threshold "80 ou 100 (%)"
    timestamp created_at
  }
```

## Mídia, jobs e transcrição

```mermaid
erDiagram
  MEDIA ||--o{ MEDIA : "comprimida a partir de"
  MEDIA ||--o| MEDIA_UPLOAD_SESSIONS : "enviada por"
  MEDIA ||--o{ MEDIA_SHARES : "compartilhada"
  USERS ||--o{ MEDIA_SHARES : "recebe"
  MEDIA ||--o{ TRANSCRIPTS : "gera"
  TRANSCRIPTS ||--o{ SPEAKERS : "identifica"
  TRANSCRIPTS ||--o{ TRANSCRIPT_SEGMENTS : "contém"
  TRANSCRIPTS ||--o{ TRANSCRIPT_EDITS : "registra"
  SPEAKERS ||--o{ TRANSCRIPT_SEGMENTS : "fala em"
  USERS ||--o{ JOBS : "solicita"

  MEDIA {
    uuid id PK
    uuid institution_id FK
    uuid author_id FK
    uuid source_media_id FK "original, se comprimida"
    string original_filename
    string content_type
    bigint size_bytes
    int declared_duration_seconds "informada pelo navegador"
    float duration_seconds "medida pelo ffprobe"
    string audio_codec
    string video_codec
    int width
    int height
    boolean has_audio
    string validation_error
    string storage_bucket "media-raw | media-processed"
    string storage_key
    string multipart_upload_id
    string status "UPLOADING | PROCESSING | READY | FAILED | CANCELED"
    timestamp created_at
  }

  MEDIA_UPLOAD_SESSIONS {
    uuid media_id PK
    uuid institution_id FK
    uuid author_id FK
    string storage_bucket
    string storage_key
    string multipart_upload_id
    string original_filename
    string content_type
    bigint size_bytes
    int declared_duration_seconds
    int total_parts
    string status
    timestamp created_at
    timestamp expires_at "24 horas"
  }

  MEDIA_SHARES {
    uuid id PK
    uuid media_id FK
    uuid user_id FK
  }

  JOBS {
    uuid id PK
    uuid institution_id FK
    uuid requested_by_id FK
    string type
    string state "QUEUED | PROCESSING | COMPLETED | FAILED | CANCELED"
    int progress "0 a 100"
    string error
    int attempts
    string resource_type "media, document..."
    uuid resource_id
    json payload
    json result
    string idempotency_key
    string celery_task_id
    timestamp created_at
    timestamp updated_at
  }

  TRANSCRIPTS {
    uuid id PK
    uuid institution_id FK
    uuid media_id FK
    string language "pt-BR"
    int version "sobe a cada edição"
    timestamp created_at
    timestamp updated_at
  }

  SPEAKERS {
    uuid id PK
    uuid institution_id FK
    uuid transcript_id FK
    string name "Falante 1 até ser renomeado"
    uuid merged_into_id FK "destino, se mesclado"
    timestamp created_at
  }

  TRANSCRIPT_SEGMENTS {
    uuid id PK
    uuid institution_id FK
    uuid transcript_id FK
    uuid speaker_id FK
    int start_ms
    int end_ms
    string text
    float confidence "0 a 1"
  }

  TRANSCRIPT_EDITS {
    uuid id PK
    uuid institution_id FK
    uuid transcript_id FK
    uuid editor_id FK
    int version
    string action "transcript.segment_updated | speaker_renamed | speakers_merged"
    json details
    timestamp created_at
  }
```

Um job aponta para o que processa por `resource_type` e `resource_id`, não por chave
estrangeira. Cada edição de transcrição sobe a versão, grava um `TRANSCRIPT_EDITS` e um
evento de auditoria na mesma transação. Renomear um falante muda o nome em todos os
trechos dele; mesclar reatribui os trechos ao destino e guarda a origem com
`merged_into_id`.

## Modelos e documentos

```mermaid
erDiagram
  TEMPLATES ||--o{ TEMPLATE_VERSIONS : "publica"
  TEMPLATE_VERSIONS ||--o{ DOCUMENTS : "estrutura"
  DOCUMENTS ||--o{ DOCUMENT_VERSIONS : "histórico"
  USERS ||--o{ DOCUMENTS : "autor"
  USERS ||--o{ DOCUMENT_VERSIONS : "editor"

  TEMPLATES {
    uuid id PK
    uuid institution_id FK "vazio = modelo do sistema"
    string system_key "ATA, OFICIO... nos modelos padrão"
    uuid created_by_id FK
    string name
    string category "ATA | OFICIO | MEMORANDO | PRESTACAO_CONTAS"
    string description
    boolean is_system_default
    boolean is_active
    int current_version_number
    timestamp created_at
    timestamp updated_at
  }

  TEMPLATE_VERSIONS {
    uuid id PK
    uuid template_id FK
    uuid institution_id FK
    uuid published_by_id FK
    int version_number
    json fields_schema "campos tipados"
    string body_format "HTML | DOCX"
    bytes body_content
    timestamp created_at
  }

  DOCUMENTS {
    uuid id PK
    uuid institution_id FK
    uuid author_id FK
    uuid template_version_id FK
    string title
    string status "DRAFT | IN_VALIDATION | APPROVED | RETURNED"
    int current_version_number
    timestamp created_at
    timestamp updated_at
  }

  DOCUMENT_VERSIONS {
    uuid id PK
    uuid institution_id FK
    uuid document_id FK
    uuid editor_id FK
    int version_number
    string title
    json sections "texto por seção"
    json extracted_fields "campos e evidências"
    string status "estado no momento da versão"
    string change_type "CREATED | EDITED | SECTION_REGENERATED | RESTORED | STATUS_CHANGED"
    string change_note
    int restored_from_version_number
    string llm_provider
    string llm_model
    int llm_input_tokens
    int llm_output_tokens
    timestamp created_at
  }
```

Os PDFs e DOCX exportados não têm tabela própria: ficam no bucket `documents` do Silo,
numa chave definida no `payload` do job de exportação e registrada na auditoria
(`document.exported`).
