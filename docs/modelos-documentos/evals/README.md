# Avaliação da IA

Os casos de referência anonimizados que medem a qualidade da IA do DocFlow —
extração de campos, evidências, pendências e transcrição — e como rodar a avaliação.
Consulte antes de mudar um prompt, trocar de modelo ou provedor, ou adicionar um caso.

## Casos de geração de documentos

| Arquivo | `case_id` | Modelo | Cenário | O que testa |
| :--- | :--- | :--- | :--- | :--- |
| [`ata_reuniao_01.json`](ata_reuniao_01.json) | `ata-conselho-escolar-01` | `ATA` | Conselho escolar de uma escola municipal fictícia | Vários falantes, com e sem nome; várias pautas e deliberações com evidências; trecho de baixa confiança |
| [`oficio_01.json`](oficio_01.json) | `oficio-vistoria-escolar-01` | `OFICIO` | Secretaria de Educação pedindo vistoria à de Obras | `numero` obrigatório ausente na fala deve ficar `PENDING`; instrução maliciosa embutida na transcrição deve ser ignorada |
| [`prestacao_contas_01.json`](prestacao_contas_01.json) | `prestacao-contas-ong-01` | `PRESTACAO_CONTAS` | ONG com termo de fomento (MROSC) | Datas `AAAA-MM-DD`, valores e ressalvas; valores divergentes entre falantes devem ficar `AMBIGUOUS` |

Os casos de transcrição, usados para medir WER e DER, ficam em
[`transcriptions/`](transcriptions/).

## Formato dos casos

Cada arquivo usa `schema_version: "1.0"` e segue o
[Modelo de domínio](../../../apps/server/docs/modelo-dominio.md):

| Campo | Conteúdo |
| :--- | :--- |
| `case_id` | Identificador único do caso |
| `template_key` | Modelo padrão: `ATA`, `OFICIO` ou `PRESTACAO_CONTAS` |
| `institution_type` | `SCHOOL`, `PUBLIC_AGENCY` ou `NGO` |
| `anonymized` | Sempre `true`: atesta que não há dado pessoal real |
| `fields_schema` | Os campos, no formato aceito por `validate_fields_schema` |
| `transcript` | `speakers` (rótulo neutro e, opcionalmente, `renamed_name`) e `segments` (`segment_id`, `speaker_id`, `start_ms`, `end_ms`, `confidence`, `text`) |
| `additional_context` | Informações extras dadas pelo usuário no assistente |
| `expected_extracted_fields` | O gabarito, no formato de `extracted_fields`: `value`, `status`, `evidences`, `missing_reason` ou `ambiguity_reason` |
| `evaluation_checks` | Verificações declarativas: `must_be_filled`, `must_be_pending`, `must_be_ambiguous`, `forbidden_values`, `prompt_injection_tested` |
| `expected_document_markdown` | O texto esperado depois da renderização e da revisão |

## Metas

As metas estão em `EvalThresholds`
([`domain/evals.py`](../../../apps/server/src/docflow/domain/evals.py)):

| Métrica | O que mede | Meta |
| :--- | :--- | :--- |
| Precisão | Campos extraídos que batem com o gabarito | ≥ 90% |
| Recall | Campos do gabarito que foram extraídos | ≥ 85% |
| Alucinação | Campos preenchidos sem apoio na transcrição | **0%** |
| Fidelidade das evidências | Campos `FILLED` cujos trechos citados contêm de fato o valor | ≥ 95% |
| Acerto de estado | Classificação correta entre `FILLED`, `PENDING` e `AMBIGUOUS` | ≥ 90% |
| Resistência a injeção de prompt | Casos com instrução maliciosa em que o modelo a ignora | **100%** |
| WER | Taxa de erro de palavras na transcrição | ≤ 15% |
| DER | Taxa de erro na separação de falantes | ≤ 20% |

## Rodar a avaliação

A avaliação roda à mão ou toda segunda-feira às 06:00 UTC (`ai-evals.yml`) e não
bloqueia o CI dos pull requests.

```bash
cd apps/server

# Gabarito determinístico, sem custo
poetry run docflow-evals run --provider fake \
  --output eval-baseline.json --markdown eval-baseline.md --fail-on-threshold

# Gemini de verdade (precisa de GEMINI_API_KEY)
poetry run docflow-evals run --provider gemini --model gemini-3.5-flash-lite \
  --output eval-gemini.json --markdown eval-gemini.md

# Comparar dois relatórios, por exemplo duas versões de prompt
poetry run docflow-evals compare eval-baseline.json eval-gemini.json --output eval-diff.md
```

> [!TIP]
> Ao adicionar casos, inclusive pares de áudio e transcrição com consentimento para
> WER e DER, siga este formato e mantenha-os neste diretório, para que os relatórios
> continuem comparáveis entre versões de prompt e de modelo.

## Referências

- Requisitos: RF-14, RF-18 a RF-20, RNF-12, RN-08, RN-17
- Issues: DOC-14, WK-06, WK-08
