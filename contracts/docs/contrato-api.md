# Contrato da API

As convenções da API REST do DocFlow e o catálogo de endpoints por área. A
especificação completa — schemas de entrada e saída, códigos de resposta — está em
[`contracts/openapi.json`](../openapi.json), gerado pelo backend; este documento
explica o que o OpenAPI não diz: regras de acesso, efeitos colaterais e limites.

## Convenções

- Todos os endpoints de negócio ficam sob `/api/v1`. Só `/health` e `/ready` ficam na
  raiz.
- Requisições e respostas são JSON, com propriedades em `snake_case`.
- Identificadores são UUIDs; datas e horários, ISO 8601 em UTC
  (`2026-11-11T14:30:00Z`).
- Toda resposta traz o cabeçalho `X-Request-ID` — o enviado pelo cliente ou um gerado
  pela API —, que também aparece nos logs.
- Operações que criam jobs aceitam o cabeçalho `Idempotency-Key`: repetir a chave
  devolve o mesmo job, e reutilizá-la para outro recurso retorna `409`.

## Autenticação

As rotas autenticadas exigem o cabeçalho:

```http
Authorization: Bearer <access_token>
```

O login devolve `access_token` (JWT, 15 minutos) e `refresh_token` (7 dias), e
`/auth/refresh` troca o refresh token por um par novo. O access token carrega:

```json
{
  "sub": "550e8400-e29b-41d4-a716-446655440000",
  "institution_id": "123e4567-e89b-12d3-a456-426614174000",
  "role": "ADMIN",
  "email": "maria@escola.org",
  "iat": 1794407400,
  "exp": 1794408300
}
```

> [!IMPORTANT]
> A instituição vem sempre do token, nunca de um parâmetro ou do corpo da requisição.
> Um recurso de outra instituição responde `404`, sem revelar que existe.

### Perfis

- **`ADMIN`** — tudo o que o funcionário faz, mais a gestão de usuários, modelos da
  instituição, configurações, cotas, consentimento de IA, auditoria e LGPD.
- **`EMPLOYEE`** — envia mídias, comprime, transcreve, gera documentos e valida
  documentos de outros usuários.

Por padrão ninguém valida o próprio documento; o `ADMIN` pode liberar isso para a
instituição.

## Erros

A maior parte dos erros usa o formato padrão do FastAPI:

```json
{ "detail": "Somente documentos em validação podem ser aprovados" }
```

Erros de validação de entrada (`422`) trazem em `detail` a lista de problemas, com
`loc`, `msg` e `type` de cada um.

Três casos usam Problem Details (RFC 9457, `application/problem+json`) com
`request_id`: erro interno (`500`), corpo grande demais (`413`) e cota esgotada (veja
[Cotas e consumo](#cotas-e-consumo)).

| Status | Quando |
| :--- | :--- |
| `200` | Leitura, atualização ou ação síncrona concluída |
| `201` | Recurso criado |
| `202` | Job criado; a resposta traz o job ou o estado da tarefa |
| `204` | Exclusão ou logout, sem corpo |
| `401` | Token ausente, inválido ou expirado; credenciais erradas |
| `403` | Sem permissão para a ação, ou consentimento de IA desligado |
| `404` | Recurso inexistente ou de outra instituição |
| `409` | Conflito de estado: e-mail ou CNPJ já usado, versão desatualizada, documento fora do estado esperado, campos obrigatórios pendentes na aprovação |
| `413` | Corpo da requisição acima de `MAX_REQUEST_BODY_BYTES` |
| `422` | Entrada inválida ou regra violada: mídia acima de 10 GB ou 2h30, formato não aceito, cota esgotada, devolução sem justificativa |
| `429` | Limite de tentativas no login ou na recuperação de senha, com `Retry-After` |
| `500` | Falha inesperada; os detalhes ficam no log, ligados ao `request_id` |

## Paginação

Há dois formatos, conforme o endpoint:

- **Por página** — `page` (a partir de 1) e `page_size` (padrão 20; máximo 100, ou 50
  na busca). A resposta traz `items`, `total`, `page`, `page_size` e `total_pages`.
  Usado em usuários, modelos, documentos, transcrições, trechos, auditoria e busca.
- **Por deslocamento** — `limit` e `offset`. A resposta traz `items` e `total`. Usado
  em mídias e jobs.

Só usuários e transcrições aceitam `search`, `sort_by` e `sort_order`. Os demais filtros
de cada lista estão no OpenAPI.

## Endpoints

### Saúde

| Método | Rota | Acesso | O que faz |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Pública | Responde se o processo está no ar |
| `GET` | `/ready` | Pública | Lista o estado do PostgreSQL, do Redis e do Silo; as verificações ainda não foram implementadas, então responde `503` |

### Instituição, autenticação e usuários

| Método | Rota | Acesso | O que faz |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/institutions/register` | Pública | Cadastra a instituição, validando o CNPJ, e o primeiro `ADMIN` |
| `POST` | `/api/v1/auth/login` | Pública | Autentica por e-mail e senha e devolve os tokens |
| `POST` | `/api/v1/auth/refresh` | Refresh token | Troca o refresh token por um par novo |
| `POST` | `/api/v1/auth/logout` | Autenticado | Revoga o refresh token |
| `POST` | `/api/v1/auth/forgot-password` | Pública | Envia por e-mail um link de uso único para redefinir a senha |
| `POST` | `/api/v1/auth/reset-password` | Pública | Redefine a senha com o token do e-mail |
| `GET` | `/api/v1/auth/me` | Autenticado | Dados do usuário logado e da instituição |
| `GET` | `/api/v1/institution` | Autenticado | Dados cadastrais, consentimento de IA, política de autoaprovação, prazo de retenção, cotas próprias e consumo (`usage`) |
| `PATCH` | `/api/v1/institution` | `ADMIN` | Atualiza nome, e-mail, telefone, endereço, `retention_days` (7 a 3650) e cotas; registra o antes e depois na auditoria |
| `PATCH` | `/api/v1/institutions/ai-processing-consent` | `ADMIN` | Liga ou desliga o consentimento para IA em nuvem (`{"enabled": bool}`) |
| `GET` | `/api/v1/institutions/document-approval-policy` | Autenticado | Diz se o autor pode validar o próprio documento |
| `PATCH` | `/api/v1/institutions/document-approval-policy` | `ADMIN` | Libera ou bloqueia a autoaprovação; auditado |
| `GET` | `/api/v1/users` | `ADMIN` | Lista os usuários, com filtros por perfil e situação |
| `POST` | `/api/v1/users` | `ADMIN` | Cria um usuário na instituição |
| `PATCH` | `/api/v1/users/{user_id}` | `ADMIN` | Altera nome, perfil ou situação; recusa desativar o último `ADMIN` |

No `PATCH /institution`, `cnpj` e `institution_type` não podem ser alterados, e campos
fora da lista retornam `422`. `phone` e `address` vazios limpam o valor.

> [!NOTE]
> Enquanto o consentimento de IA estiver desligado — o padrão —, transcrição, geração,
> revisão e regeneração de seção respondem `403`. Se ele for revogado com um job já na
> fila, o worker falha o job sem chamar o provedor.

### Mídias

| Método | Rota | Acesso | O que faz |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/media/uploads/init` | Autenticado | Valida tamanho, duração, formato e cota de armazenamento; cria a mídia em `UPLOADING` e inicia o upload multipart |
| `POST` | `/api/v1/media/{media_id}/uploads/presign-parts` | Quem iniciou ou `ADMIN` | URLs assinadas para enviar as partes direto ao Silo |
| `POST` | `/api/v1/media/{media_id}/uploads/complete` | Quem iniciou ou `ADMIN` | Conclui o upload com as partes e ETags e cria o job de validação |
| `POST` | `/api/v1/media/{media_id}/uploads/abort` | Quem iniciou ou `ADMIN` | Cancela o envio e libera as partes no Silo |
| `GET` | `/api/v1/media` | Autenticado | Lista as mídias acessíveis, com filtros por situação, tipo e nome |
| `GET` | `/api/v1/media/{media_id}` | Com acesso à mídia | Detalhes, URL assinada para o player, `latest_transcript_id` e `source_media_id` |
| `POST` | `/api/v1/media/{media_id}/shares` | Autor ou `ADMIN` | Compartilha com outro usuário da instituição |
| `DELETE` | `/api/v1/media/{media_id}/shares/{user_id}` | Autor ou `ADMIN` | Remove o compartilhamento |
| `POST` | `/api/v1/media/{media_id}/compress` | Com acesso à mídia | Cria o job de compressão; veja abaixo |
| `DELETE` | `/api/v1/media/{media_id}` | Autor ou `ADMIN` | Apaga os arquivos no Silo e o registro, e libera a cota de armazenamento |

O fluxo de envio está em
[Upload de mídias grandes](../../apps/server/docs/upload-multipart.md).

**Compressão.** O corpo é `{"profile": "LIGHT" | "HIGH_QUALITY" | "AUDIO_ONLY"}`, e a
resposta é `202` com o job `VIDEO_COMPRESSION` da mídia original. O resultado é sempre
uma nova mídia `READY`, com `source_media_id` apontando para a original, que nunca é
alterada. Compressão não consome cota.

| Perfil | Saída |
| :--- | :--- |
| `LIGHT` | H.264 até 720p, CRF 28, AAC 96 kbps — `-leve.mp4` |
| `HIGH_QUALITY` | H.264 até 1080p, CRF 22, AAC 160 kbps — `-alta-qualidade.mp4` |
| `AUDIO_ONLY` | AAC 128 kbps — `-somente-audio.m4a` |

Sem `Idempotency-Key`, pedir de novo a mesma mídia com o mesmo perfil devolve o job
existente. Mídia fora de `READY` retorna `409`; perfil de vídeo para mídia sem vídeo,
ou `AUDIO_ONLY` para mídia sem áudio, retorna `422`.

### Jobs

| Método | Rota | Acesso | O que faz |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/jobs` | Autenticado | Cria um job (exceto compressão, que tem rota própria) |
| `GET` | `/api/v1/jobs` | Autenticado | Lista jobs, com filtros por `state`, `job_type` e `media_id` |
| `GET` | `/api/v1/jobs/{job_id}` | Autenticado | Estado, progresso e erro do job |
| `GET` | `/api/v1/jobs/{job_id}/events` | Autenticado | Progresso em tempo real por Server-Sent Events |
| `POST` | `/api/v1/jobs/{job_id}/cancel` | Autenticado | Cancela um job na fila ou em execução |
| `POST` | `/api/v1/jobs/{job_id}/retry` | Autenticado | Reprocessa um job que falhou ou foi cancelado |
| `POST` | `/api/v1/jobs/{job_id}/reprocess` | Autenticado | O mesmo que `retry` |

O job de compressão traz o objeto `compression`, com o perfil e o tamanho original
desde a criação, e a mídia gerada (`output_media_id`, nome e tamanho) ao concluir.
Cancelar interrompe o FFmpeg e descarta a saída parcial.

### Transcrições

| Método | Rota | Acesso | O que faz |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/media/{media_id}/transcribe` | Com acesso à mídia | Cria o job de transcrição; aceita `language` (padrão `pt-BR`) e `expected_speakers` |
| `GET` | `/api/v1/transcripts` | Autenticado | Lista as transcrições das mídias acessíveis, com filtro por `media_id` e busca pelo nome do arquivo |
| `GET` | `/api/v1/transcripts/{transcript_id}` | Com acesso à mídia | Metadados e falantes |
| `GET` | `/api/v1/transcripts/{transcript_id}/segments` | Com acesso à mídia | Trechos paginados |
| `GET` | `/api/v1/transcripts/{transcript_id}/segments/{segment_id}` | Com acesso à mídia | Um trecho |
| `PATCH` | `/api/v1/transcripts/{transcript_id}/segments/{segment_id}` | Com acesso à mídia | Corrige o texto e/ou troca o falante do trecho |
| `PATCH` | `/api/v1/transcripts/{transcript_id}/speakers/{speaker_id}` | Com acesso à mídia | Renomeia o falante em todos os trechos |
| `POST` | `/api/v1/transcripts/{transcript_id}/speakers/{speaker_id}/merge` | Com acesso à mídia | Passa os trechos do falante para outro e marca a origem como mesclada |
| `GET` | `/api/v1/transcripts/{transcript_id}/edits` | Com acesso à mídia | Histórico numerado das edições, com autor e detalhes |
| `GET` | `/api/v1/transcripts/{transcript_id}/export` | Com acesso à mídia | Exporta em `txt`, `docx`, `srt` ou `vtt` (`?format=`) |

Tem acesso a uma mídia — e às transcrições dela — o autor, os administradores e os
usuários com quem ela foi compartilhada. O job de transcrição aponta para a mídia; ao
concluir, a transcrição aparece em `latest_transcript_id`.

### Modelos de documento

| Método | Rota | Acesso | O que faz |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/templates` | Autenticado | Lista os modelos padrão e os da instituição |
| `GET` | `/api/v1/templates/{template_id}` | Autenticado | Detalhes e versão atual, com `fields_schema` |
| `POST` | `/api/v1/templates` | `ADMIN` | Cria um modelo da instituição e publica a versão 1 |
| `POST` | `/api/v1/templates/{template_id}/versions` | `ADMIN` | Publica uma nova versão imutável |
| `GET` | `/api/v1/templates/{template_id}/versions` | Autenticado | Lista as versões, da mais nova para a mais antiga |
| `GET` | `/api/v1/templates/{template_id}/versions/{version_number}` | Autenticado | Uma versão, com o corpo em HTML ou DOCX (Base64) |
| `PATCH` | `/api/v1/templates/{template_id}` | `ADMIN` | Altera nome, categoria, descrição ou `is_active` |
| `DELETE` | `/api/v1/templates/{template_id}` | `ADMIN` | Desativa o modelo, preservando as versões |

Os modelos padrão do sistema não podem ser alterados nem desativados. O formato dos
campos está no [Modelo de domínio](../../apps/server/docs/modelo-dominio.md#campos-do-modelo).

### Documentos

| Método | Rota | Acesso | O que faz |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/documents/generate` | Autenticado, com consentimento de IA | Cria o job de geração a partir de `template_id`, `transcript_ids` (1 a 20) e `extra_context` |
| `POST` | `/api/v1/documents` | Autenticado | Cria um documento em branco, em `DRAFT` |
| `GET` | `/api/v1/documents` | Autenticado | Lista os documentos que o usuário pode ver |
| `GET` | `/api/v1/documents/pending-validation` | Autenticado | Documentos aguardando validação |
| `GET` | `/api/v1/documents/{document_id}` | Autor, `ADMIN` ou qualquer usuário durante a validação | Documento e versão atual |
| `PATCH` | `/api/v1/documents/{document_id}` | Autor ou `ADMIN` | Edita título e seções, com `change_note` opcional |
| `PATCH` | `/api/v1/documents/{document_id}/fields/{field_key}` | Autor ou `ADMIN` | Preenche um campo `PENDING` ou `AMBIGUOUS`, validando o tipo |
| `POST` | `/api/v1/documents/{document_id}/sections/{section_key}/regenerate` | Autor ou `ADMIN`, com consentimento de IA | Regenera uma seção com a IA, na hora, com `instruction` opcional |
| `POST` | `/api/v1/documents/{document_id}/review` | Autenticado, com consentimento de IA | Cria o job de revisão automática: inconsistências, ortografia e aderência ao modelo |
| `POST` | `/api/v1/documents/{document_id}/submit-validation` | Autor ou `ADMIN` | Envia para validação e avisa os possíveis validadores |
| `POST` | `/api/v1/documents/{document_id}/approve` | Outro usuário ativo | Aprova; recusa com `409` se houver campo obrigatório pendente ou ambíguo |
| `POST` | `/api/v1/documents/{document_id}/return` | Outro usuário ativo | Devolve com `justification` obrigatória e avisa o autor |
| `GET` | `/api/v1/documents/{document_id}/versions` | Com acesso ao documento | Histórico de versões |
| `GET` | `/api/v1/documents/{document_id}/versions/{version_number}` | Com acesso ao documento | Uma versão |
| `GET` | `/api/v1/documents/{document_id}/diff` | Com acesso ao documento | Compara duas versões (`?from_version=&to_version=`) |
| `POST` | `/api/v1/documents/{document_id}/restore` | Autor ou `ADMIN` | Copia uma versão antiga para uma nova versão em `DRAFT` |
| `POST` | `/api/v1/documents/{document_id}/exports` | Com acesso ao documento | Cria o job de exportação em `docx` ou `pdf` (`202`) |
| `GET` | `/api/v1/documents/{document_id}/exports/{job_id}` | Com acesso ao documento | Estado da exportação e, ao concluir, a URL assinada para download |

- Toda alteração exige `expected_version_number`. Se o documento mudou nesse meio
  tempo, a API responde `409`, em vez de sobrescrever a edição de outra pessoa.
- Editar um documento aprovado ou devolvido cria uma nova versão em `DRAFT`; um
  documento em validação não pode ser editado.
- O job de geração aponta, ao concluir, para o documento criado (`resource_id`).
- Os estados e quem pode validar estão no
  [Modelo de domínio](../../apps/server/docs/modelo-dominio.md#estados-do-documento).

### Painel, busca, auditoria e LGPD

| Método | Rota | Acesso | O que faz |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/dashboard/summary` | Autenticado | Indicadores do painel |
| `GET` | `/api/v1/search` | Autenticado | Busca em documentos, mídias e transcrições |
| `GET` | `/api/v1/audit` | `ADMIN` | Trilha de auditoria, com filtros por usuário, ação, tipo de recurso e período |
| `GET` | `/api/v1/audit/{log_id}` | `ADMIN` | Um evento de auditoria |
| `POST` | `/api/v1/lgpd/data-subject-requests` | `ADMIN` | Exporta ou anonimiza os dados de um usuário |

**Painel.** Traz documentos e mídias por situação, jobs em andamento (até 10, com o
nome do recurso) e até 10 atividades recentes. O `ADMIN` vê a instituição inteira
(`activity_scope: "institution"`); os demais veem os próprios documentos, os em
validação, as mídias acessíveis, os próprios jobs e a própria atividade
(`activity_scope: "user"`).

**Busca.** O parâmetro `q` tem de 1 a 200 caracteres; cada termo casa por prefixo, e
todos precisam casar. `types` restringe a `document`, `media` ou `transcript`. Busca no
título e nas seções da versão atual dos documentos, no nome do arquivo das mídias e no
texto e falantes das transcrições, sempre respeitando o acesso a cada recurso. No
PostgreSQL usa `tsvector` em português com índices GIN; no SQLite, `LIKE`. A resposta
traz `counts` por tipo.

**Auditoria.** Não há rota de escrita: cada caso de uso grava os próprios eventos.

**LGPD.** O corpo é `{"request_type": "EXPORT" | "DELETE", "subject_user_id": uuid}`,
e a resposta é síncrona.

- `EXPORT` devolve os dados cadastrais e os registros ligados ao usuário — mídias,
  compartilhamentos, documentos e versões de sua autoria, edições de transcrição, jobs,
  modelos e eventos de auditoria —, sem o conteúdo de transcrições e documentos nem a
  senha.
- `DELETE` anonimiza o usuário — nome, e-mail e senha substituídos, situação
  `INACTIVE`, compartilhamentos removidos —, mas preserva a autoria e a auditoria.
  Repetir o pedido devolve `already_anonymized`.
- Anonimizar a si mesmo ou o último `ADMIN` ativo retorna `409`.

Veja também [Governança de dados e LGPD](../../docs/lgpd-governanca-dados.md).

## Rotinas agendadas

O Celery Beat dispara estas tarefas na fila `io` (horários em UTC):

| Tarefa | Quando | O que faz |
| :--- | :--- | :--- |
| `docflow.tasks.io.consolidate_usage` | Diariamente, 02:00 | Corrige o consumo de armazenamento registrado pela soma real das mídias |
| `docflow.tasks.io.purge_expired_media` | Diariamente, 03:00 | Apaga as mídias criadas há mais de `retention_days`, com transcrições, falantes, trechos, edições e compartilhamentos; documentos e auditoria ficam |
| `docflow.tasks.io.cleanup_temp_files` | Diariamente, 04:00 | Limpa arquivos temporários dos workers |
| `docflow.tasks.io.cleanup_abandoned_uploads` | De hora em hora, no minuto 15 | Aborta no Silo os envios expirados e marca a mídia como `FAILED` |

A retenção é idempotente: se o Silo falhar, a mídia fica para a próxima execução. Cada
mídia removida gera o evento `media.expired`.

## Cotas e consumo

Cada instituição tem três cotas. Os padrões vêm da configuração da API, e o `ADMIN`
pode definir valores próprios em `PATCH /api/v1/institution`:

| Métrica | Em `usage` | Período | Padrão | Variável | Valor próprio |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `TRANSCRIPTION_SECONDS` | minutos | mês (UTC) | 600 min | `QUOTA_TRANSCRIPTION_MINUTES` | `quota_transcription_minutes`, 1 a 1.000.000 |
| `LLM_TOKENS` | tokens de entrada e saída | mês (UTC) | 5.000.000 | `QUOTA_LLM_TOKENS` | `quota_llm_tokens`, 1 a 10.000.000.000 |
| `STORAGE_BYTES` | bytes | saldo atual | 100 GiB | `QUOTA_STORAGE_GB` | `quota_storage_bytes`, 1 a 100 TiB |

- **Registro.** Os minutos entram ao concluir a transcrição; os tokens, a cada chamada
  ao LLM (geração, revisão e regeneração); os bytes, ao concluir um envio ou gravar uma
  mídia comprimida, e saem quando a mídia é excluída.
- **Bloqueio.** Só pedidos novos são bloqueados; jobs já na fila terminam. Envio e
  transcrição também são recusados se o pedido não couber no que resta. Cota `0`
  bloqueia o recurso.
- **Avisos.** Os administradores recebem e-mail ao atingir 80% e 100% de cada cota,
  uma vez por métrica, limite e mês. Aumentar a cota libera de novo os avisos de
  percentuais que o consumo deixou de atingir.
- **Leitura.** `GET /api/v1/institution` devolve em `usage` o período e, por métrica,
  `used`, `limit`, `default_limit`, `unit`, `percent_used` e `exceeded`. `null` nos
  campos `quota_*` significa usar o padrão.
- Uma cota abaixo do consumo atual é aceita: ela passa a aparecer como esgotada.

Cota esgotada responde `422` em Problem Details:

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

Em `quota`, os valores estão na unidade da métrica — segundos, tokens ou bytes — e
`resets_at` é `null` para armazenamento.

## Referências

- Requisitos: RF-01 a RF-03, RF-05 a RF-31, RNF-16
- Regras de negócio: RN-01, RN-02, RN-05, RN-07 a RN-10, RN-12, RN-14 a RN-18
- Issues: BE-20, BE-23, FE-03, DOC-11, WK-02, WK-11
