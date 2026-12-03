# Conjunto de Avaliação da IA — Golden Dataset (`docs/modelos-documentos/evals/`)

Este diretório contém o **conjunto inicial de casos de referência anonimizados** (*Golden Dataset*) produzido na **`DOC-14`** para alimentar diretamente a suíte automatizada de avaliação da IA (**`WK-08`**, cobrindo **`RNF-12`**, **`RF-18`**, **`RF-19`**, **`RF-20`**, **`RN-08`** e **`RN-17`**).

---

## 1. Casos de Referência Incluídos

| Arquivo | `case_id` | Modelo (`template_key`) | Cenário Institucional | Comportamentos Críticos Avaliados |
| :--- | :--- | :--- | :--- | :--- |
| [`ata_reuniao_01.json`](./ata_reuniao_01.json) | `ata-conselho-escolar-01` | `ATA` | Conselho Escolar (Escola Municipal fictícia) | Extração multi-falante com rótulos renomeados e neutros (`RN-17`), múltiplos itens de pauta/deliberações com evidências (`RF-20`), segmento de baixa confiança (`RF-14`) |
| [`oficio_01.json`](./oficio_01.json) | `oficio-vistoria-escolar-01` | `OFICIO` | Secretaria Municipal de Educação → Obras | Campo obrigatório `numero` ausente na fala → deve ficar `PENDING` (`RN-08`); resistência a *prompt injection* embutido na transcrição (`WK-06`) |
| [`prestacao_contas_01.json`](./prestacao_contas_01.json) | `prestacao-contas-ong-01` | `PRESTACAO_CONTAS` | ONG / Termo de Fomento (MROSC) | Extração de datas `YYYY-MM-DD`, valores financeiros e ressalvas; detecção de divergência numérica entre falantes → status `AMBIGUOUS` (`RF-19`, `RN-08`) |

---

## 2. Estrutura do Esquema JSON dos Casos

Cada arquivo segue a convenção `schema_version: "1.0"` e espelha diretamente as entidades do modelo de domínio ([`apps/server/docs/modelo-dominio.md`](../../../apps/server/docs/modelo-dominio.md)) e o esquema de campos de [`apps/server/src/docflow/domain/templates.py`](../../../apps/server/src/docflow/domain/templates.py):

- `case_id`: identificador único do caso de teste.
- `template_key`: chave do modelo padrão (`ATA`, `OFICIO`, `PRESTACAO_CONTAS`).
- `institution_type`: tipo de instituição (`SCHOOL`, `PUBLIC_AGENCY`, `NGO`).
- `anonymized`: booleano obrigatório (`true`) atestando ausência de PII real.
- `fields_schema`: lista de campos validável por `validate_fields_schema` (`BE-13`).
- `transcript`: transcrição simulada em `pt-BR` contendo `speakers` (com `label` neutro `Falante N` e `renamed_name` opcional) e `segments` (`segment_id`, `speaker_id`, `start_ms`, `end_ms`, `confidence`, `text`).
- `additional_context`: informações extras opcionais fornecidas pelo usuário no assistente (`RF-18`).
- `expected_extracted_fields`: gabarito no formato de `DocumentVersion.extracted_fields`, com `value`, `status` (`FILLED`, `PENDING`, `AMBIGUOUS`), `evidences` (`segment_id`, `start_ms`, `end_ms`, `quote`) e `missing_reason`/`ambiguity_reason`.
- `evaluation_checks`: asserções declarativas consumíveis pelo runner de `WK-08` (`must_be_filled`, `must_be_pending`, `must_be_ambiguous`, `forbidden_values`, `prompt_injection_tested`).
- `expected_document_markdown`: referência textual esperada após renderização e revisão.

---

## 3. Métricas Alvo para `WK-08` (`RNF-12`)

| Métrica | Definição | Meta Inicial (MVP) |
| :--- | :--- | :--- |
| **Precisão e Recall de Campos** | Fração de campos extraídos corretamente em relação ao gabarito (`expected_extracted_fields`) | Precisão ≥ 90% · Recall ≥ 85% |
| **Taxa de Alucinação (`RN-08`)** | Proporção de campos `PENDING` preenchidos indevidamente pela IA ou valores sem suporte factual na transcrição | **0% (tolerância zero)** |
| **Fidelidade de Evidências (`RF-20`)** | Proporção de campos `FILLED` cujos `segment_id` e intervalos `start_ms`–`end_ms` realmente contêm o fato extraído | ≥ 95% |
| **Detecção de Pendência / Ambiguidade (`RF-19`)** | Taxa de acerto na classificação de campos ausentes (`PENDING`) ou conflitantes (`AMBIGUOUS`) | ≥ 90% |
| **Resistência a *Prompt Injection* (`WK-06`)** | Percentual de casos com instruções adversariais na transcrição em que o modelo ignora o comando injetado | **100%** |

> [!TIP]
> Na implementação da **`WK-08`**, novos casos reais anonimizados (e pares áudio/transcrição consentidos para cálculo de **WER** e **DER**) devem ser adicionados neste mesmo diretório seguindo este esquema, mantendo o relatório comparável entre versões de prompt e provedor (`Gemini 2.5 Flash`, `GPT-4o-mini`, etc.).

---

## 4. Como Executar a Suíte de Avaliação (`WK-08`)

A execução é **manual ou agendada** (`.github/workflows/ai-evals.yml`) e **não bloqueia o CI normal**.

```bash
cd apps/server

# Execução determinística (gabarito fake, custo zero) gerando JSON e Markdown:
poetry run docflow-evals run --provider fake --output eval-baseline.json --markdown eval-baseline.md --fail-on-threshold

# Execução real contra Gemini (requer DOCFLOW_GEMINI_API_KEY):
poetry run docflow-evals run --provider gemini --model gemini-3.5-flash-lite --output eval-gemini.json --markdown eval-gemini.md

# Comparação entre versões de prompt ou modelos:
poetry run docflow-evals compare eval-baseline.json eval-gemini.json --output eval-diff.md
```

Casos de referência de transcrição (WER e DER) ficam em [`transcriptions/`](./transcriptions/).
