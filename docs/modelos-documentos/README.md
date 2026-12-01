# Catálogo de Modelos de Documentos Reais Anonimizados (`docs/modelos-documentos/`)

Este diretório reúne a coleção oficial de **modelos de documentos administrativos reais anonimizados** do **DocFlow** (`Ata de Reunião`, `Ofício` e `Prestação de Contas`) e o **conjunto inicial de avaliação da IA (*Golden Dataset*)** para a suíte de *evals*.

Esta entrega atende diretamente à issue **`DOC-14`**, cobre os requisitos **`RF-16`** (modelos padrão do sistema) e **`RNF-12`** (confiabilidade da IA e avaliação periódica), serve de referência para o enriquecimento dos modelos padrão implementados em **`BE-13`** (`apps/server/src/docflow/domain/templates.py`), orienta os prompts versionados de **`WK-06`** e desbloqueia a implementação da suíte automatizada de avaliação em **`WK-08`**.

---

## 1. Inventário da Coleção

| Documento | Código (`system_key`) | Público-alvo Principal | Referência Normativa / Prática | Arquivo do Modelo | Caso de Avaliação (`WK-08`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Ata de Reunião** | `ATA` | Escolas (Conselho Escolar), Secretarias, Órgãos Públicos e ONGs | Práticas administrativas de lavratura de atas colegiadas e gestão pública/escolar | [`ata-reuniao.md`](./ata-reuniao.md) | [`evals/ata_reuniao_01.json`](./evals/ata_reuniao_01.json) |
| **Ofício** *(Padrão Ofício)* | `OFICIO` | Secretarias, Escolas Públicas, Autarquias e ONGs | Manual de Redação da Presidência da República (3ª ed., 2018) e Decreto nº 9.758/2019 | [`oficio.md`](./oficio.md) | [`evals/oficio_01.json`](./evals/oficio_01.json) |
| **Prestação de Contas** | `PRESTACAO_CONTAS` | ONGs (MROSC), Associações de Pais e Mestres (PDDE) e Convênios Públicos | Lei nº 13.019/2014 (MROSC) e diretrizes de prestação de contas FNDE/PDDE | [`prestacao-contas.md`](./prestacao-contas.md) | [`evals/prestacao_contas_01.json`](./evals/prestacao_contas_01.json) |

> [!NOTE]
> **Sobre o Memorando (`MEMORANDO`):** A 3ª edição do *Manual de Redação da Presidência da República* (2018) unificou o **Aviso**, o **Ofício** e o **Memorando** em uma única espécie denominada **Padrão Ofício**. No DocFlow, o código `MEMORANDO` permanece disponibilizado no seed inicial de `BE-13` (`RF-16`) para instituições que ainda adotam comunicação interna sob essa nomenclatura, utilizando a mesma disciplina formal descrita em [`oficio.md`](./oficio.md) com a adição do campo explícito `remetente`.

---

## 2. Protocolo de Anonimização e Conformidade LGPD

Todos os documentos de exemplo e casos de avaliação deste diretório passaram por sanitização rigorosa em conformidade com a **LGPD (Lei nº 13.709/2018, Art. 5º, XI e Art. 12)** e com a política de governança documentada em [`docs/lgpd-governanca-dados.md`](../lgpd-governanca-dados.md):

| Categoria de Dado Original | Técnica de Anonimização Aplicada | Exemplo Adotado na Coleção |
| :--- | :--- | :--- |
| **Órgãos, escolas e ONGs** | Substituição integral por entidades fictícias padronizadas | `Escola Municipal Exemplo Alpha`, `Secretaria Municipal de Educação — Município Exemplo`, `Associação Comunitária Exemplo Beta` |
| **Pessoas físicas (servidores, docentes, conselheiros)** | Nomes sintéticos fictícios sem correspondência com pessoas reais ou rótulos neutros (`Falante 1..N`) | `Ana Paula Silva (fictício)`, `Carlos Eduardo Mendes (fictício)`, `Falante 1` |
| **CNPJ / CPF / Matrícula / RG** | Máscaras sintéticas reservadas ou placeholders explícitos | `00.000.000/0001-00`, `[CPF_ANONIMIZADO]`, `MAT-0001` |
| **Endereços, telefones e e-mails** | Domínios reservados (`RFC 2606`, `.example`) e endereços fictícios | `Rua das Flores, nº 100 — Centro — Município Exemplo/EX`, `contato@escola-alpha.example` |
| **Processos administrativos e notas fiscais** | Numeração sequencial sintética sem vínculo com processos reais | `Processo nº 00000.000000/2026-00`, `NF-e nº 000.101` |
| **Dados sensíveis (Art. 5º, II) e menores (Art. 14)** | Remoção integral; nenhum dado real de saúde, filiação ou estudante está presente | Substituído por descrições agregadas (ex.: *"turmas do 6º ao 9º ano"*) |

### Checklist de Segurança e Zero PII
- [x] Nenhum nome real de servidor público, cidadão, estudante, fornecedor ou instituição consta nos arquivos.
- [x] Nenhum CNPJ, CPF, telefone, e-mail real, número de processo SEI real ou chave/segredo consta nos arquivos.
- [x] Rótulos iniciais de diarização respeitam a regra **`RN-17`** (`Falante 1`, `Falante 2`, ...).
- [x] Todos os casos de avaliação testam explicitamente a regra **`RN-08`** (campos sem evidência permanecem `PENDING` ou `AMBIGUOUS`; a IA jamais inventa valores).

---

## 3. Alinhamento com os Modelos Padrão do Backend (`BE-13`)

Os modelos padrão do sistema estão definidos em [`apps/server/src/docflow/domain/templates.py`](../../apps/server/src/docflow/domain/templates.py) (`SYSTEM_DEFAULT_TEMPLATES`) e validados por `validate_fields_schema`, que suporta os tipos `text`, `date` e `list` com regras opcionais (`min_length`, `max_length`, `pattern`, `min_date`, `max_date`, `min_items`, `max_items`, `item_pattern`).

A tabela abaixo consolida os **campos base ativos em `BE-13`** e os **campos estendidos recomendados** (extraídos dos documentos reais coletados) para evolução dos templates institucionais ou versão 2 dos modelos padrão:

| Modelo (`system_key`) | Campos Base Ativos em `BE-13` | Campos Estendidos dos Documentos Reais (Opcionais/Evolução) |
| :--- | :--- | :--- |
| **`ATA`** | `data_reuniao` (`date`, obrig.), `participantes` (`list`, obrig.), `pauta` (`text`, obrig.), `deliberacoes` (`list`, obrig.) | `numero_ata` (`text`), `instituicao` (`text`), `local_reuniao` (`text`), `horario_inicio` (`text`), `horario_termino` (`text`), `encaminhamentos` (`list`), `responsavel_lavratura` (`text`) |
| **`OFICIO`** | `numero` (`text`, obrig.), `data` (`date`, obrig.), `destinatario` (`text`, obrig.), `assunto` (`text`, obrig.), `corpo` (`text`, obrig.) | `orgao_emissor` (`text`), `local_emissao` (`text`), `cargo_destinatario` (`text`), `numero_processo` (`text`), `fecho` (`text`), `remetente_nome` (`text`), `remetente_cargo` (`text`) |
| **`PRESTACAO_CONTAS`** | `periodo_inicio` (`date`, obrig.), `periodo_fim` (`date`, obrig.), `responsavel` (`text`, obrig.), `despesas` (`list`, obrig.), `observacoes` (`text`, opc.) | `instituicao` (`text`), `numero_termo` (`text`), `valor_repasse` (`text`), `total_despesas` (`text`), `saldo_final` (`text`), `metas_cumpridas` (`list`) |

---

## 4. Como Utilizar no Fluxo de IA e Avaliação (`WK-06` e `WK-08`)

1. **Engenharia de Prompts (`WK-06`):** utilize as seções *"Anatomia do Documento"* e *"Regras de Extração para IA"* de cada modelo (`ata-reuniao.md`, `oficio.md`, `prestacao-contas.md`) para redigir prompts versionados específicos por categoria documental.
2. **Renderização e Exportação (`BE-18` / `WK-10`):** os blocos HTML/Jinja2 documentados em cada modelo respeitam exatamente as chaves do `fields_schema` e podem ser usados diretamente no motor de renderização HTML→DOCX/PDF.
3. **Suíte de Evals (`WK-08`):** consulte [`evals/README.md`](./evals/README.md) para detalhes do esquema JSON dos 3 casos de referência (`ata_reuniao_01.json`, `oficio_01.json`, `prestacao_contas_01.json`) e das métricas de precisão, recall, rastreabilidade de evidências (`RF-20`) e taxa zero de alucinação (`RN-08`).
