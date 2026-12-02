# Contrato da API do DocFlow (`contracts/docs/contrato-api.md`)

Este diretório armazena o contrato oficial de comunicação entre o **Backend (`apps/server`)** e o **Frontend (`apps/web`)**, baseado na especificação **OpenAPI 3.1**.

- Durante o desenvolvimento do backend (`BE-23`), o FastAPI exporta automaticamente o esquema `contracts/openapi.json`.
- O frontend gera o seu cliente HTTP e tipos TypeScript (`FE-03`) diretamente a partir de `contracts/openapi.json`.

Abaixo estão definidas as convenções globais e o catálogo de endpoints por módulo de domínio (`DOC-11`).

---

## 1. Convenções Gerais e Versionamento

- **Prefixo de Versão:** Todos os endpoints de negócio utilizam o prefixo `/api/v1` (ex.: `https://api.<dominio>/api/v1/...`).
- **Formato de Dados:**
  - Requisições e respostas utilizam `Content-Type: application/json; charset=utf-8` (respostas de erro utilizam `application/problem+json`).
  - Identificadores (`id`, `institution_id`, etc.) são sempre **UUID v4**.
  - Datas e horários são sempre em **ISO 8601 UTC** (`2026-11-11T14:30:00Z`).
  - Nomes de propriedades JSON utilizam `snake_case` (nativo do FastAPI/Pydantic).
- **Rastreabilidade (`X-Request-ID`):**
  - Toda requisição recebe (ou gera) um cabeçalho `X-Request-ID`, devolvido na resposta e incluído nos logs estruturados e em respostas de erro.

---

## 2. Autenticação e Autorização (JWT + Multi-Tenant)

### 2.1. Envio do Token
Todas as rotas autenticadas exigem o cabeçalho HTTP:
```http
Authorization: Bearer <access_token>
```

### 2.2. Conteúdo do Token (`access_token`)
O `access_token` (JWT assinado, validade padrão de **15 minutos**) carrega no *payload*:
```json
{
  "sub": "550e8400-e29b-41d4-a716-446655440000",
  "institution_id": "123e4567-e89b-12d3-a456-426614174000",
  "role": "ADMIN",
  "exp": 1794408300
}
```
> **Isolamento Multi-Tenant (`RN-01`):** O `institution_id` **nunca** é lido de parâmetros de URL ou do corpo enviado pelo cliente para filtrar dados; ele é sempre extraído do token JWT autenticado e injetado na sessão do PostgreSQL (RLS).

### 2.3. Perfis de Acesso (`role`)
- `ADMIN` (**Administrador da instituição**): acesso total à instituição, gestão de usuários, modelos institucionais, configurações/cotas, auditoria e todos os fluxos de mídia/documentos, incluindo a política de autoaprovação.
- `EMPLOYEE` (**Funcionário**): envio de mídias, compressão, transcrição, geração de documentos e validação de documentos da instituição em revisão (`RN-07`). A autoaprovação é bloqueada por padrão para ambos os perfis.

---

## 3. Convenção de Erros (RFC 9457 — Problem Details)

Qualquer erro retornado pela API (`4xx` ou `5xx`) segue estritamente a **RFC 9457 (`application/problem+json`)**:

```json
{
  "type": "https://api.docflow.com.br/errors/mandatory-fields-pending",
  "title": "Não é possível aprovar documento com campos obrigatórios pendentes",
  "status": 422,
  "detail": "Existem 2 campos obrigatórios marcados como PENDING ou AMBIGUOUS.",
  "instance": "/api/v1/documents/9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d/approve",
  "request_id": "req_01JCD9X8K3M2",
  "errors": [
    {
      "field": "extracted_fields.data_reuniao",
      "code": "field_pending",
      "message": "O campo obrigatório 'Data da Reunião' está pendente de preenchimento."
    }
  ]
}
```

### Códigos de Status HTTP Padronizados

| Status HTTP | Quando é utilizado |
| :--- | :--- |
| `200 OK` | Leitura, atualização ou ação síncrona concluída. |
| `201 Created` | Criação de recurso síncrono (instituição, usuário, modelo, rascunho). |
| `202 Accepted` | Tarefa assíncrona enfileirada no Celery (devolve o objeto `Job` criado). |
| `204 No Content` | Exclusão ou logout concluído sem corpo de retorno. |
| `400 Bad Request` | JSON malformado ou parâmetros inválidos na requisição. |
| `401 Unauthorized` | Token ausente, expirado ou credenciais de login inválidas. |
| `403 Forbidden` | Usuário autenticado sem permissão (`role` insuficiente ou usuário inativo). |
| `404 Not Found` | Recurso inexistente ou pertencente a outra instituição (nunca revela existência entre tenants). |
| `409 Conflict` | Conflito de estado (ex.: CNPJ/e-mail já cadastrado, versão desatualizada, campos obrigatórios pendentes ou documento fora do estado esperado). |
| `413 Content Too Large` | Arquivo declarado acima de 10 GB (`RN-05`). |
| `422 Unprocessable Entity` | Violação de validação ou regra de negócio (ex.: vídeo > 2h30, cota esgotada, aprovar documento com campo obrigatório pendente, devolver sem justificativa). |
| `429 Too Many Requests` | Limite de requisições excedido (*rate limit* em login/recuperação de senha). |
| `500 Internal Server Error` | Falha interna inesperada (detalhes técnicos ficam apenas no log com `request_id`). |

---

## 4. Convenção de Paginação, Ordenação e Filtros

Todos os endpoints de listagem aceitam os seguintes *query parameters*:

- `page`: número da página começando em `1` (padrão: `1`).
- `page_size`: itens por página (padrão: `20`, máximo: `100`).
- `search`: busca textual opcional (título, nome, conteúdo via `tsvector`).
- `sort_by`: campo de ordenação (padrão: `created_at` ou `updated_at`).
- `sort_order`: `asc` ou `desc` (padrão: `desc`).

### Formato de Resposta Paginada
```json
{
  "items": [],
  "total": 54,
  "page": 1,
  "page_size": 20,
  "total_pages": 3
}
```

---

## 5. Catálogo de Endpoints por Contexto (`/api/v1`)

### 5.1. Saúde e Operação (`shared`)
| Método | Rota | Autenticação | Descrição |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Pública | Verifica se o processo da API está vivo (*liveness*). |
| `GET` | `/ready` | Pública | Verifica conectividade com PostgreSQL, Redis e Silo (*readiness*). |

### 5.2. Autenticação e Identidade (`identity`)
| Método | Rota | Acesso | Descrição |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/institutions/register` | Pública | Cadastra nova instituição (valida CNPJ) e seu primeiro `ADMIN` (`RF-01`, `RN-02`). |
| `GET` | `/api/v1/institutions/document-approval-policy` | Autenticado | Consulta se a autoaprovação está habilitada para a instituição. |
| `PATCH` | `/api/v1/institutions/document-approval-policy` | `ADMIN` | Configura se o autor pode aprovar o próprio documento; desabilitado por padrão e auditado (`RN-07`). |
| `POST` | `/api/v1/auth/login` | Pública | Autentica por e-mail/senha e retorna `access_token` + `refresh_token` (`RF-02`). |
| `POST` | `/api/v1/auth/refresh` | Pública (Token) | Rotaciona o `refresh_token` e emite novo `access_token`. |
| `POST` | `/api/v1/auth/logout` | Autenticado | Revoga o `refresh_token` atual. |
| `POST` | `/api/v1/auth/forgot-password` | Pública | Envia link com token de uso único por e-mail para redefinir senha. |
| `POST` | `/api/v1/auth/reset-password` | Pública | Redefine a senha usando o token recebido por e-mail. |
| `GET` | `/api/v1/auth/me` | Autenticado | Retorna os dados do usuário logado e da sua instituição. |
| `GET` | `/api/v1/institution` | Autenticado | Consulta os dados cadastrais da instituição do usuário (`id`, `name`, `institution_type`, `cnpj`, `email`, `phone`, `address`, `created_at`), o consentimento de IA em nuvem (`ai_processing_enabled`, `RN-15`) a política de autoaprovação (`allow_author_self_approval`, `RN-07`), o prazo de retenção de mídias e transcrições (`retention_days`, padrão `90`, `RN-14`), as cotas próprias (`quota_transcription_minutes`, `quota_llm_tokens`, `quota_storage_bytes`; `null` = padrão da plataforma) e o consumo/cotas efetivas em `usage` (`RN-16`, ver seção 6). |
| `PATCH` | `/api/v1/institution` | `ADMIN` | Atualiza parcialmente `name`, `email`, `phone`, `address` (`RF-01`) `retention_days` (inteiro entre `7` e `3650`; `null`, texto ou fora do intervalo retornam `422`, `RN-14`/`RF-30`) e as cotas `quota_transcription_minutes`, `quota_llm_tokens` e `quota_storage_bytes` (inteiro positivo ou `null` para voltar ao padrão; ver seção 6, `RN-16`); `phone`/`address` vazios ou `null` limpam o valor. `cnpj` e `institution_type` são imutáveis: qualquer campo fora da lista retorna `422`. Registra `institution_update` na auditoria com o diff. Consentimento de IA e autoaprovação têm rotas próprias. |
| `PATCH` | `/api/v1/institutions/ai-processing-consent` | `ADMIN` | Liga/desliga o consentimento institucional para processamento por IA em nuvem (`{"enabled": bool}`, `RN-15`); auditado. O estado atual é lido em `GET /api/v1/institution`. Desligado por padrão: enquanto estiver desligado, transcrição (`POST /api/v1/media/{media_id}/transcribe`, `POST /api/v1/jobs` com `type` `TRANSCRIPTION`/`DOCUMENT_GENERATION`/`DOCUMENT_REVIEW` e o reprocessamento desses jobs), geração e regeneração de seção retornam `403`, e o worker falha o job sem chamar o provedor se o consentimento for revogado depois do enfileiramento. |
| `GET` | `/api/v1/users` | `ADMIN` | Lista usuários da instituição (paginado, filtro por `role` e `status`). |
| `POST` | `/api/v1/users` | `ADMIN` | Cria/convida novo usuário na instituição (`RF-03`). |
| `PATCH` | `/api/v1/users/{user_id}` | `ADMIN` | Edita nome, perfil (`ADMIN`/`EMPLOYEE`) ou status (`ACTIVE`/`INACTIVE`, impedindo desativar o último `ADMIN`, `RN-02`). |

### 5.3. Mídia e Upload Multipart de 10 GB (`media`)
| Método | Rota | Acesso | Descrição |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/media/uploads/init` | Autenticado | Valida tamanho (`≤ 10 GB`), duração (`≤ 2h30`) e formato; cria `Media` (`UPLOADING`) e inicia Multipart Upload no Silo (`RF-05`, `RN-05`). Bloqueado com `422 quota-exceeded` se o armazenamento usado + `size_bytes` passar da cota (`RN-16`). |
| `POST` | `/api/v1/media/{media_id}/uploads/presign-parts` | Autenticado | Retorna URLs pré-assinadas para o navegador enviar partes de **50 MB** direto ao Silo (`https://s3.<dominio>`). |
| `POST` | `/api/v1/media/{media_id}/uploads/complete` | Autenticado | Finaliza o Multipart Upload com a lista de `{part_number, etag}` e dispara o job `ffprobe` (`WK-02`). |
| `POST` | `/api/v1/media/{media_id}/uploads/abort` | Autenticado | Cancela o upload em andamento e remove partes órfãs no Silo. |
| `GET` | `/api/v1/media` | Autenticado | Lista mídias da instituição (filtros por status, tipo e busca textual, `RF-07`). Cada item traz `latest_transcript_id` (transcrição mais recente da mídia ou `null`). |
| `GET` | `/api/v1/media/{media_id}` | Autenticado | Retorna detalhes da mídia + URL pré-assinada temporária para player/download `latest_transcript_id` (ou `null`) e `source_media_id` (mídia original quando esta foi gerada por compressão; senão `null`; também na listagem). |
| `POST` | `/api/v1/media/{media_id}/shares` | Autor ou administrador | Compartilha a mídia com um usuário da mesma instituição. |
| `DELETE` | `/api/v1/media/{media_id}/shares/{user_id}` | Autor ou administrador | Remove o compartilhamento da mídia. |
| `POST` | `/api/v1/media/{media_id}/compress` | Autenticado com acesso à mídia | Enfileira na fila `cpu` a compressão ilimitada com `{"profile": "LIGHT" \| "HIGH_QUALITY" \| "AUDIO_ONLY"}` e retorna `202 Accepted` com o `Job` (`type = VIDEO_COMPRESSION`, `resource_type = MEDIA`, `resource_id` = mídia original). Aceita `Idempotency-Key`; sem ela, a mesma mídia com o mesmo perfil devolve o job em fila/execução/concluído (perfis diferentes geram jobs diferentes); chave reutilizada para outra mídia/perfil retorna `409`. Mídia fora de `READY` retorna `409`; perfil de vídeo para mídia sem vídeo ou `AUDIO_ONLY` sem áudio retorna `422`. A saída é sempre uma **nova mídia** (`READY`, autor = solicitante, `source_media_id` = original); o original nunca é alterado (`RF-08`, `RN-18`). Perfis: `LIGHT` (H.264 até 720p, CRF 28, AAC 96k, `-leve.mp4`), `HIGH_QUALITY` (H.264 até 1080p, CRF 22, AAC 160k, `-alta-qualidade.mp4`), `AUDIO_ONLY` (AAC 128k, `-somente-audio.m4a`). |
| `DELETE` | `/api/v1/media/{media_id}` | Autenticado | Exclui a mídia do Silo e seus artefatos derivados (`RF-07`, `RF-30`). |

### 5.4. Jobs Assíncronos (`shared` / `jobs`)
| Método | Rota | Acesso | Descrição |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/jobs` | Autenticado | Cria/enfileira um job assíncrono; aceita `Idempotency-Key` e retorna `202 Accepted` com o objeto `Job`. |
| `GET` | `/api/v1/jobs` | Autenticado | Lista jobs da instituição (filtro por `status`, `job_type`, `media_id`, `document_id`). |
| `GET` | `/api/v1/jobs/{job_id}` | Autenticado | Consulta estado atual (`QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`, `CANCELED`) e `progress_percent` (`RF-09`). |
| `GET` | `/api/v1/jobs/{job_id}/events` | Autenticado | Stream Server-Sent Events (SSE) de progresso em tempo real. |
| `POST` | `/api/v1/jobs/{job_id}/cancel` | Autenticado | Cancela job em fila ou em execução. |
| `POST` | `/api/v1/jobs/{job_id}/retry` | Autenticado | Reprocessa um job que falhou ou foi cancelado (`RF-09`). |
| `POST` | `/api/v1/jobs/{job_id}/reprocess` | Autenticado | Alias explícito de reprocessamento de um job que falhou ou foi cancelado. |

> **Compressão (`VIDEO_COMPRESSION`):** o `Job` traz `compression` (`null` nos demais tipos) com `profile` e `original_size_bytes` desde a criação e, ao concluir, `output_media_id`, `output_filename` e `output_size_bytes` — o comparativo antes/depois e o download da nova mídia (`GET /api/v1/media/{output_media_id}`). O job pertence à mídia original, então `GET /api/v1/jobs?media_id={original}` o encontra. O progresso vem do FFmpeg (`-progress`); cancelar interrompe o FFmpeg e descarta a saída parcial; o reprocessamento volta para a fila `cpu`. `POST /api/v1/jobs` não cria compressão (`422`): use a rota da mídia, que recebe o perfil.

### 5.5. Transcrições e Diarização (`transcription`)
| Método | Rota | Acesso | Descrição |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/media/{media_id}/transcribe` | Autenticado | Solicita transcrição com diarização; aceita `language` (padrão `pt-BR`) e `expected_speakers` opcional e retorna `202 Accepted` com o `Job` (`RF-10`). O job aponta para a mídia (`resource_type` `MEDIA`); ao concluir, a transcrição é localizada por `GET /api/v1/transcripts?media_id=` ou pelo `latest_transcript_id` da mídia. Bloqueado com `422 quota-exceeded` se os minutos do mês + a duração da mídia passarem da cota (`RN-16`). |
| `GET` | `/api/v1/transcripts` | Autenticado | Lista transcrições paginadas das mídias acessíveis ao usuário (autor, administradores e compartilhados), da mais recente para a mais antiga; filtro opcional `media_id` (`404` se a mídia não for da instituição, `403` sem acesso), `search` pelo nome do arquivo e `sort_by` `created_at`/`updated_at`. Cada item traz `media_id`, `media_filename`, `language`, `version`, `speakers_count`, `segments_count`, `created_at` e `updated_at` (`RF-10`, `RF-14`, `RF-18`). |
| `GET` | `/api/v1/transcripts/{transcript_id}` | Autenticado | Retorna metadados da transcrição e lista de `Speaker`s identificados. |
| `GET` | `/api/v1/transcripts/{transcript_id}/segments` | Autenticado | Lista trechos (`TranscriptSegment`) paginados com `start_ms`, `end_ms`, `speaker_id`, `content` e `confidence` (`RF-12`, `RF-14`). |
| `GET` | `/api/v1/transcripts/{transcript_id}/segments/{segment_id}` | Autenticado | Retorna um trecho específico da transcrição (`RF-14`). |
| `PATCH` | `/api/v1/transcripts/{transcript_id}/segments/{segment_id}` | Autenticado | Corrige o texto de um trecho e/ou altera seu `speaker_id`; edições exigem falante da mesma transcrição (`RF-12`). |
| `PATCH` | `/api/v1/transcripts/{transcript_id}/speakers/{speaker_id}` | Autenticado | Renomeia um falante (ex.: `"Falante 1"` → `"Marina"`); os trechos refletem o nome pelo vínculo do falante (`RF-11`, `RN-17`). |
| `POST` | `/api/v1/transcripts/{transcript_id}/speakers/{speaker_id}/merge` | Autenticado | Reatribui trechos do falante origem ao destino e marca a origem como mesclada. |
| `GET` | `/api/v1/transcripts/{transcript_id}/edits` | Autenticado | Consulta versões numeradas das edições e respectivos autores/detalhes; cada alteração também gera evento append-only de auditoria. |
| `GET` | `/api/v1/transcripts/{transcript_id}/export` | Autenticado | Exporta a transcrição em `?format=txt|docx|srt|vtt` (`RF-13`). |

### 5.6. Modelos de Documento (`templates`)
| Método | Rota | Acesso | Descrição |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/templates` | Autenticado | Lista modelos padrão do sistema (`RF-16`) e modelos da instituição (`RF-15`). |
| `GET` | `/api/v1/templates/{template_id}` | Autenticado | Retorna detalhes do modelo e sua `TemplateVersion` ativa (incluindo `fields_schema`). |
| `POST` | `/api/v1/templates` | `ADMIN` | Cria modelo institucional e publica sua versão `v1`; aceita corpo HTML/Jinja ou DOCX (máximo 10 MiB) e campos tipados com validações. |
| `POST` | `/api/v1/templates/{template_id}/versions` | `ADMIN` | Publica uma nova `TemplateVersion` imutável do modelo (`RN-12`). |
| `GET` | `/api/v1/templates/{template_id}/versions` | Autenticado | Lista versões imutáveis em ordem decrescente, paginadas, com campos e formato publicados. |
| `GET` | `/api/v1/templates/{template_id}/versions/{version_number}` | Autenticado | Consulta uma versão publicada específica, incluindo o conteúdo HTML ou DOCX codificado em Base64. |
| `PATCH` | `/api/v1/templates/{template_id}` | `ADMIN` | Atualiza nome, categoria, descrição ou ativa/desativa o modelo (`is_active`). |
| `DELETE` | `/api/v1/templates/{template_id}` | `ADMIN` | Desativa logicamente o modelo, preservando versões e referências históricas; modelos padrão não podem ser alterados/removidos. |

### 5.7. Documentos, Geração por IA e Validação (`documents`)
| Método | Rota | Acesso | Descrição |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/documents/generate` | Autenticado, consentimento institucional de IA habilitado | Enfileira geração a partir de `template_id`, `transcript_ids` acessíveis ao usuário e `extra_context`; aceita `Idempotency-Key` e retorna o job em `202 Accepted` (`RF-18`). O `resource_id` do job identifica o documento criado ao concluir. Bloqueado com `422 quota-exceeded` se a cota mensal de tokens estiver esgotada (`RN-16`); o mesmo vale para `review` e `sections/{section_key}/regenerate`. |
| `POST` | `/api/v1/documents` | Autenticado | Cria documento manualmente em `DRAFT` a partir de um modelo. |
| `GET` | `/api/v1/documents` | Autenticado | Lista documentos da instituição (filtros por `status`, `category`, `search`). |
| `GET` | `/api/v1/documents/pending-validation` | Autenticado | Lista documentos em validação da instituição para revisão por outro usuário ativo. |
| `GET` | `/api/v1/documents/{document_id}` | Autor, `ADMIN` ou usuário da instituição durante validação | Retorna o documento e sua versão atual. |
| `PATCH` | `/api/v1/documents/{document_id}/fields/{field_key}` | Autor ou administrador | Completa um campo `PENDING` ou `AMBIGUOUS`, validando o tipo/regras do modelo e criando uma nova versão `DRAFT` com origem manual (`RF-19`). |
| `PATCH` | `/api/v1/documents/{document_id}` | Autor ou `ADMIN` | Edita `title` e/ou o texto das `sections` (`RF-21`), com `change_note` opcional; exige `expected_version_number` e cria nova `DocumentVersion` em `DRAFT` (se estava `APPROVED`, a nova versão volta para `DRAFT`, `RN-09`). Campos pendentes/ambíguos são completados por `PATCH .../fields/{field_key}`. |
| `POST` | `/api/v1/documents/{document_id}/sections/{section_key}/regenerate` | Autor ou `ADMIN`, consentimento institucional de IA habilitado | Regenera com a IA uma seção específica, de forma síncrona, com `instruction` e `source_material` opcionais; exige `expected_version_number` e devolve o documento com a nova versão em `DRAFT` (`200 OK`, `RF-21`). |
| `POST` | `/api/v1/documents/{document_id}/review` | Autenticado | Executa revisão automática de inconsistências, ortografia e aderência ao modelo (`202 Accepted`, `RF-22`). |
| `POST` | `/api/v1/documents/{document_id}/submit-validation` | Autor ou `ADMIN` | Transiciona `DRAFT`/`RETURNED` para `IN_VALIDATION` e notifica os possíveis validadores. Exige `expected_version_number`. |
| `POST` | `/api/v1/documents/{document_id}/approve` | Usuário ativo da instituição, exceto o autor por padrão | Transiciona `IN_VALIDATION` para `APPROVED`; bloqueia campos obrigatórios pendentes ou ambíguos (`RN-08`) e notifica o autor. Exige `expected_version_number`. |
| `POST` | `/api/v1/documents/{document_id}/return` | Usuário ativo da instituição, exceto o autor por padrão | Transiciona `IN_VALIDATION` para `RETURNED`, exige `justification` e notifica o autor (`RN-10`). |
| `GET` | `/api/v1/documents/{document_id}/versions` | Autenticado | Lista histórico de versões (`DocumentVersion`) com suporte a comparação e restauração (`RF-26`). |
| `GET` | `/api/v1/documents/{document_id}/versions/{version_number}` | Autenticado | Retorna o conteúdo de uma versão específica (`RF-26`). |
| `GET` | `/api/v1/documents/{document_id}/diff` | Autenticado | Compara duas versões (`?from_version=&to_version=`) (`RF-26`). |
| `POST` | `/api/v1/documents/{document_id}/restore` | Autor ou `ADMIN` | Restaura `source_version_number` como uma nova versão em `DRAFT`; exige `expected_version_number` e aceita `change_note` (`RF-26`). |
| `POST` | `/api/v1/documents/{document_id}/export` | Autenticado | Gera e retorna URL assinada do arquivo exportado (`format`: `docx` ou `pdf`, `RF-23`). |

### 5.8. Dashboard, Auditoria e LGPD (`audit` / `shared`)
| Método | Rota | Acesso | Descrição |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/dashboard/summary` | Autenticado | Indicadores do painel (`RF-28`): `documents_by_status` (`DRAFT`, `IN_VALIDATION`, `APPROVED`, `RETURNED`) e `documents_total`; `media_by_status`, `media_total` e `media_processing` (`UPLOADING` + `PROCESSING`); `jobs_in_progress` (`QUEUED` + `PROCESSING`) e até 10 `processing_jobs` com `resource_name`; até 10 eventos em `recent_activity` (com `user_name`). Escopo: o `ADMIN` vê a instituição inteira (`activity_scope: "institution"`); os demais veem os próprios documentos e os em validação (regra do detalhe), as mídias acessíveis, os jobs que solicitaram e a própria atividade (`activity_scope: "user"`). Consumo de cotas ainda não exposto (BE-20). |
| `GET` | `/api/v1/search` | Autenticado | Busca global (`RF-29`) com `q` (1 a 200 caracteres; cada termo casa por prefixo e todos precisam casar), `types` opcional separado por vírgula (`document`, `media`, `transcript`; padrão: todos), `page` (até 50) e `page_size` (até 50). Documentos: título e seções da versão atual; mídias: nome do arquivo; transcrições: texto dos trechos e nome dos falantes. Isolada pela instituição do token e pelas regras de acesso de cada recurso (documento: autor, `ADMIN` ou em validação; mídia/transcrição: autor, `ADMIN` ou compartilhada). No PostgreSQL usa `tsvector` em português com índices GIN; no SQLite, `LIKE`. Resposta paginada no formato da seção 4 (mais recentes primeiro) com `counts` por tipo; cada item traz `type`, `id`, `title`, `snippet`, `status`, `media_id`, `segment_start_ms` e `updated_at`. |
| `GET` | `/api/v1/audit` | `ADMIN` | Consulta paginada (`page`, `page_size` até 100) da trilha de auditoria imutável da instituição do usuário autenticado, com filtros `user_id`, `action`, `resource_type`, `start_date` e `end_date` (`RF-27`). Não há rota de escrita: os eventos são gravados pelos próprios casos de uso. |
| `GET` | `/api/v1/audit/{log_id}` | `ADMIN` | Detalhe de um evento de auditoria da instituição do usuário autenticado (`RF-27`). |
| `POST` | `/api/v1/lgpd/data-subject-requests` | `ADMIN` | Atende, de forma síncrona (`200 OK`), a solicitação de um titular usuário da instituição (`RF-31`): corpo `{"request_type": "EXPORT" \| "DELETE", "subject_user_id": uuid}`. `EXPORT` devolve em `export` os dados cadastrais e os registros ligados ao titular (mídias enviadas, compartilhamentos recebidos, documentos e versões de sua autoria, edições de transcrição, jobs, modelos e eventos de auditoria com IP), sem conteúdo de transcrições/documentos nem senha. `DELETE` anonimiza o titular (nome, e-mail e senha substituídos, status `INACTIVE`, `anonymized_at` preenchido, compartilhamentos removidos) preservando autoria de documentos, versões e trilha de auditoria; é idempotente (`already_anonymized`) e devolve em `erasure` o comprovante com os registros mantidos. Titular de outra instituição retorna `404`; o próprio administrador ou o último `ADMIN` ativo retornam `409`. Grava `lgpd.data_subject_exported`/`lgpd.data_subject_deleted` na auditoria sem dados pessoais nos detalhes. |

### 5.9. Tarefas agendadas (`workers`)
| Tarefa Celery | Fila | Descrição |
| :--- | :--- | :--- |
| `docflow.tasks.io.purge_expired_media` | `io` | Rotina de retenção (`RN-14`, `RF-30`): para cada instituição, remove do storage (`media-raw` e `media-processed`, prefixo `<institution_id>/<media_id>/`) as mídias criadas há mais de `retention_days` e exclui transcrições, falantes, trechos, histórico de edição, compartilhamentos e sessão de upload; documentos e versões permanecem e a auditoria não é expurgada. Grava `media.expired` por mídia. Idempotente; falha no storage mantém a mídia para a próxima execução. Aceita `institution_id` opcional. O agendamento no Celery Beat é da `WK-11`. |

---

## 6. Cotas e Consumo (`RN-16`, `RNF-16`)

Cada instituição tem três cotas. Os padrões vêm das configurações da API e podem ser trocados por instituição pelo `ADMIN` da própria instituição em `PATCH /api/v1/institution` (colunas `quota_*` em `institutions`).

| Métrica (`metric`) | Unidade em `usage` | Período | Padrão | Variável |
| :--- | :--- | :--- | :--- | :--- |
| `TRANSCRIPTION_SECONDS` → `usage.transcription_minutes` | minutos | mês civil (UTC) | 600 min (10 h) | `DOCFLOW_QUOTA_TRANSCRIPTION_MINUTES` |
| `LLM_TOKENS` → `usage.llm_tokens` | tokens (entrada + saída) | mês civil (UTC) | 5.000.000 | `DOCFLOW_QUOTA_LLM_TOKENS` |
| `STORAGE_BYTES` → `usage.storage_bytes` | bytes | saldo atual (sem período) | 100 GB (GiB) | `DOCFLOW_QUOTA_STORAGE_GB` |

- **Registro**: minutos ao concluir o job de transcrição (duração do áudio, arredondada para cima em segundos); tokens a cada chamada ao LLM (geração, revisão e regeneração de seção); bytes ao concluir o upload e ao gravar mídia derivada (ex.: compressão), descontados ao excluir a mídia. A compressão em si não tem cota.
- **Bloqueio**: só novas solicitações são bloqueadas (jobs já enfileirados terminam). Transcrição e upload também são bloqueados quando a solicitação não cabe no que resta da cota. Cota `0` bloqueia o recurso.
- **Aviso**: os administradores ativos recebem e-mail ao atingir 80% e 100% de cada cota, uma única vez por métrica, limite e mês.
- **Leitura**: `GET /api/v1/institution` devolve `usage` com `period_start`, `period_end` (renovação) e, por métrica, `used`, `limit` (cota efetiva), `default_limit` (padrão da plataforma), `unit`, `percent_used` e `exceeded`; e as cotas próprias em `quota_transcription_minutes`, `quota_llm_tokens` e `quota_storage_bytes` (`null` = usa o padrão).
- **Alteração** (`ADMIN`, `PATCH /api/v1/institution`): cada campo aceita um inteiro positivo, na mesma unidade de `usage`, ou `null` para voltar ao padrão; campo omitido não muda. Fora do intervalo, `0`, decimal, texto ou booleano retornam `422`. A alteração entra no diff do evento de auditoria `institution_update` (`{"from": …, "to": …}`).

| Campo | Unidade | Intervalo |
| :--- | :--- | :--- |
| `quota_transcription_minutes` | minutos por mês | `1` a `1000000` |
| `quota_llm_tokens` | tokens por mês | `1` a `10000000000` |
| `quota_storage_bytes` | bytes | `1` a `109951162777600` (100 TiB) |

- **Cota abaixo do consumo**: é permitida; a cota passa a constar como esgotada (`exceeded`) e novas solicitações são bloqueadas. A alteração em si não envia e-mail.
- **Avisos após alterar a cota**: ao salvar, os avisos do mês já enviados para percentuais que o consumo deixou de atingir com o novo limite são liberados. Ex.: aviso de 100% enviado com cota de 1.000 tokens; com a cota aumentada para 2.000 (50% usados), os avisos de 80% e 100% voltam a ser enviados quando o consumo atingir 1.600 e 2.000 tokens no mesmo mês. Percentuais que o consumo continua atingindo não geram novo aviso.

Erro de cota esgotada (`422`, `application/problem+json`):

```json
{
  "type": "https://api.docflow.com.br/errors/quota-exceeded",
  "title": "Cota de uso esgotada",
  "status": 422,
  "detail": "A cota mensal de transcrição da instituição está esgotada: 600,0 min usados de 600,0 min. A cota é renovada em 01/01/2027 (UTC).",
  "instance": "/api/v1/media/9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d/transcribe",
  "request_id": "req_01JCD9X8K3M2",
  "quota": {
    "metric": "TRANSCRIPTION_SECONDS",
    "used": 36000,
    "limit": 36000,
    "requested": 1800,
    "resets_at": "2027-01-01T00:00:00+00:00"
  }
}
```

Em `quota`, `used`, `limit` e `requested` estão na unidade da métrica (segundos, tokens ou bytes); `resets_at` é `null` para armazenamento.
