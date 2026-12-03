# Modelo de domínio

Os conceitos do DocFlow, os nomes que eles têm no código e as regras de estado de
documentos, mídias e jobs. Leia antes de mexer nas regras de negócio ou de criar uma
tabela. As colunas de cada tabela estão nos
[Diagramas entidade-relacionamento](diagrama-er.md).

## Glossário

| Termo | No código | O que é |
| :--- | :--- | :--- |
| Instituição | `Institution` | Escola, secretaria, órgão público ou ONG que usa o DocFlow. É a unidade de isolamento: todo dado pertence a uma instituição. Guarda o consentimento para IA, o prazo de retenção e as cotas. |
| Usuário | `User` | Pessoa de uma instituição, com perfil `ADMIN` ou `EMPLOYEE` e situação `ACTIVE` ou `INACTIVE`. |
| Mídia | `Media` | Vídeo ou áudio de uma reunião, guardado no Silo. Uma versão comprimida é uma nova mídia que aponta para a original (`source_media_id`); a original nunca é alterada. |
| Sessão de envio | `MediaUploadSession` | O upload multipart em andamento de uma mídia, com o total de partes e a validade de 24 horas. |
| Compartilhamento de mídia | `MediaShare` | Dá a outro usuário acesso a uma mídia. |
| Job | `Job` | Tarefa em segundo plano executada pelos workers, com tipo, estado, progresso de 0 a 100 e tentativas. |
| Transcrição | `Transcript` | O texto de uma mídia em português, com falantes e trechos. |
| Falante | `Speaker` | Uma voz identificada na transcrição. Nasce com nome neutro (*Falante 1*, *Falante 2*…) e pode ser renomeado ou mesclado a outro. |
| Trecho | `TranscriptSegment` | Fala contínua de um falante, com início e fim em milissegundos, texto e confiança entre 0 e 1. |
| Edição de transcrição | `TranscriptEdit` | Registro imutável de cada correção de texto, renomeação ou mesclagem de falantes, com autor e detalhes. |
| Modelo de documento | `Template` | Estrutura de um tipo de documento: ata, ofício, memorando ou prestação de contas. Pode ser um modelo padrão do sistema, visível a todas as instituições, ou exclusivo de uma instituição. |
| Versão do modelo | `TemplateVersion` | Fotografia imutável de um modelo publicado: os campos tipados e o corpo em HTML com Jinja ou em DOCX. |
| Documento | `Document` | Documento administrativo de uma instituição, com autor, estado e a versão do modelo usada. |
| Versão do documento | `DocumentVersion` | Fotografia imutável de um documento: título, seções, campos extraídos, estado e o tipo de mudança que a criou. |
| Evidência | dentro de `extracted_fields` | O trecho da transcrição que sustenta o valor de um campo preenchido pela IA. |
| Registro de auditoria | `AuditLog` | Evento imutável de quem fez o quê e quando: login, envio, geração, edição, aprovação, exportação, exclusão. |
| Lançamento de consumo | `UsageRecord` | Uma entrada no consumo da instituição: segundos transcritos, tokens de LLM ou bytes armazenados. O uso é a soma dos lançamentos. |
| Alerta de cota | `QuotaAlert` | Marca que a instituição já foi avisada de ter passado de um limite no período. |

## Como as entidades se relacionam

```mermaid
flowchart TB
  subgraph Identidade["Identidade, auditoria e consumo"]
    INST["Institution"]
    USR["User"]
    AUD["AuditLog"]
    USG["UsageRecord e QuotaAlert"]
  end

  subgraph Midia["Mídia, jobs e transcrição"]
    MED["Media"]
    UPS["MediaUploadSession"]
    JOB["Job"]
    TRN["Transcript"]
    SPK["Speaker"]
    SEG["TranscriptSegment"]
    TED["TranscriptEdit"]
  end

  subgraph Docs["Modelos e documentos"]
    TPL["Template"]
    TPV["TemplateVersion"]
    DOC["Document"]
    DCV["DocumentVersion"]
  end

  INST --> USR & MED & DOC & JOB & AUD & USG
  USR -->|envia| MED
  MED --> UPS
  MED -->|gera| TRN
  TRN --> SPK & SEG & TED
  SPK --> SEG
  TPL --> TPV
  TPV -->|estrutura| DOC
  DOC --> DCV
  SEG -.->|evidência| DCV
```

A ligação entre um documento e as transcrições não é uma tabela: a geração recebe de 1
a 20 transcrições, e cada campo preenchido aponta para os trechos que usou.

## Campos do modelo

Cada versão de modelo traz em `fields_schema` a lista de campos. Cada campo tem
`key`, `label`, `type` (`text`, `date` ou `list`), `required`, uma `description`
opcional e regras de `validation` conforme o tipo — `min_length`, `max_length` e
`pattern` para texto, `min_date` e `max_date` para datas, `min_items` e `max_items`
para listas:

```json
[
  {
    "key": "data_reuniao",
    "label": "Data da reunião",
    "type": "date",
    "required": true,
    "description": "Data em que a reunião ocorreu",
    "validation": { "min_date": "2020-01-01" }
  },
  {
    "key": "participantes",
    "label": "Participantes",
    "type": "list",
    "required": true,
    "validation": { "min_items": 1 }
  }
]
```

O corpo do modelo é HTML com sintaxe Jinja, validada na publicação, ou um arquivo DOCX
de até 10 MiB. Cada publicação cria uma nova `TemplateVersion` numerada; desativar um
modelo não apaga as versões. Os quatro modelos padrão — ata, ofício, memorando e
prestação de contas — são criados na instalação e não podem ser alterados pelas
instituições.

## Campos extraídos e evidências

A IA devolve cada campo com um estado: `FILLED`, `PENDING` (não encontrado) ou
`AMBIGUOUS` (a gravação traz informações conflitantes). Um campo preenchido cita os
trechos que o sustentam; um campo sem valor explica o motivo:

```json
{
  "data_reuniao": {
    "value": "2026-11-10",
    "status": "FILLED",
    "confidence": 0.98,
    "evidences": [
      {
        "transcript_id": "8f14e45f-…",
        "segment_id": "3c91a110-…",
        "start_ms": 12400,
        "end_ms": 18900,
        "quote": "Damos início à reunião ordinária do conselho hoje, dia 10 de novembro."
      }
    ]
  },
  "numero_processo": {
    "value": null,
    "status": "PENDING",
    "confidence": 0.0,
    "evidences": [],
    "missing_reason": "O número do processo não foi mencionado na gravação."
  }
}
```

O backend confere cada evidência: o trecho precisa existir numa das transcrições
usadas, e os tempos vêm do trecho, não da IA.

> [!IMPORTANT]
> Um documento só pode ser aprovado quando todos os campos obrigatórios estão
> `FILLED` e têm valor. Um campo obrigatório `PENDING` ou `AMBIGUOUS` bloqueia a
> aprovação com `409`.

## Estados do documento

```mermaid
stateDiagram-v2
  [*] --> DRAFT : criado ou gerado pela IA
  DRAFT --> DRAFT : edição, regeneração de seção ou restauração
  DRAFT --> IN_VALIDATION : autor envia para validação
  IN_VALIDATION --> APPROVED : validador aprova
  IN_VALIDATION --> RETURNED : validador devolve com justificativa
  RETURNED --> IN_VALIDATION : autor reenvia
  RETURNED --> DRAFT : autor edita
  APPROVED --> DRAFT : edição cria uma nova versão em rascunho
```

- Quem valida é outro usuário com acesso ao documento. O próprio autor só pode
  aprovar ou devolver se a instituição permitir (`allow_author_self_approval`).
- A devolução exige uma justificativa.
- Um documento em validação não pode ser editado até a decisão.
- Toda mudança — edição, regeneração, restauração ou troca de estado — cria uma nova
  `DocumentVersion` (`change_type`: `CREATED`, `EDITED`, `SECTION_REGENERATED`,
  `RESTORED` ou `STATUS_CHANGED`). Restaurar copia uma versão antiga para uma nova; o
  histórico nunca é alterado.

## Estados da mídia

```mermaid
stateDiagram-v2
  [*] --> UPLOADING : envio iniciado, limites conferidos
  UPLOADING --> PROCESSING : todas as partes enviadas
  UPLOADING --> CANCELED : usuário cancela
  UPLOADING --> FAILED : envio expira após 24 horas
  PROCESSING --> READY : ffprobe confirma integridade, áudio e duração
  PROCESSING --> FAILED : arquivo corrompido, sem áudio ou longo demais
```

Uma mídia comprimida já nasce `READY`. Excluir uma mídia — pelo usuário ou pela
política de retenção — apaga os arquivos no Silo e o registro no banco, junto com as
transcrições dela; a exclusão fica na auditoria.

## Estados do job

```mermaid
stateDiagram-v2
  [*] --> QUEUED : criado no banco e publicado no Redis
  QUEUED --> PROCESSING : worker assume
  QUEUED --> CANCELED : cancelado antes de começar
  PROCESSING --> PROCESSING : progresso de 0 a 100
  PROCESSING --> COMPLETED : concluído
  PROCESSING --> QUEUED : falha transitória, nova tentativa
  PROCESSING --> FAILED : erro definitivo ou tentativas esgotadas
  PROCESSING --> CANCELED : cancelado durante a execução
  FAILED --> QUEUED : reprocessamento pedido pelo usuário
  CANCELED --> QUEUED : reprocessamento pedido pelo usuário
```

Os tipos de job são `METADATA_EXTRACTION`, `VIDEO_COMPRESSION`, `TRANSCRIPTION`,
`DOCUMENT_GENERATION`, `DOCUMENT_REVIEW` e `DOCUMENT_EXPORT`. As transições permitidas
estão em [`domain/jobs.py`](../src/docflow/domain/jobs.py).

## Referências

- Requisitos: RF-05 a RF-12, RF-14 a RF-16, RF-19 a RF-21, RF-24 a RF-26, RNF-04
- Regras de negócio: RN-01, RN-04 a RN-12, RN-14 a RN-18
