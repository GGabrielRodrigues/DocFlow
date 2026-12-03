# Modelos de documentos

A coleção de modelos de documentos administrativos que servem de base aos modelos
padrão do DocFlow, com exemplos anonimizados, e o conjunto de casos usado para avaliar
a IA. Consulte ao mudar um modelo padrão, escrever prompts ou criar casos de avaliação.

## A coleção

| Documento | `system_key` | Público principal | Referência | Caso de avaliação |
| :--- | :--- | :--- | :--- | :--- |
| [Ata de reunião](ata-reuniao.md) | `ATA` | Conselhos escolares, secretarias, órgãos públicos e ONGs | Prática de atas de órgãos colegiados | [`ata_reuniao_01.json`](evals/ata_reuniao_01.json) |
| [Ofício](oficio.md) | `OFICIO` | Secretarias, escolas públicas, autarquias e ONGs | Manual de Redação da Presidência (3ª ed., 2018) e Decreto nº 9.758/2019 | [`oficio_01.json`](evals/oficio_01.json) |
| [Prestação de contas](prestacao-contas.md) | `PRESTACAO_CONTAS` | ONGs (MROSC), associações de pais e mestres (PDDE) e convênios | Lei nº 13.019/2014 e orientações do FNDE para o PDDE | [`prestacao_contas_01.json`](evals/prestacao_contas_01.json) |

> [!NOTE]
> O Manual de Redação de 2018 unificou aviso, ofício e memorando no **Padrão Ofício**.
> O DocFlow mantém o modelo padrão `MEMORANDO` para instituições que ainda usam o nome
> na comunicação interna: ele segue as regras do [Ofício](oficio.md) e acrescenta o campo
> `remetente`.

## Campos dos modelos padrão

Os modelos padrão estão em `SYSTEM_DEFAULT_TEMPLATES`
([`domain/templates.py`](../../apps/server/src/docflow/domain/templates.py)), validados
por `validate_fields_schema`. Os tipos são `text`, `date` e `list`, com regras opcionais
(`min_length`, `max_length`, `pattern`, `min_date`, `max_date`, `min_items`,
`max_items`, `item_pattern`).

| Modelo | Campos (obrigatórios em negrito) | Campos recomendados para evolução |
| :--- | :--- | :--- |
| `ATA` | **`data_reuniao`**, **`participantes`**, **`pauta`**, **`deliberacoes`**, `responsaveis`, `prazos`, `encaminhamentos` | `numero_ata`, `instituicao`, `local_reuniao`, `horario_inicio`, `horario_termino`, `responsavel_lavratura` |
| `OFICIO` | **`numero`**, **`data`**, **`destinatario`**, **`assunto`**, **`corpo`** | `orgao_emissor`, `local_emissao`, `cargo_destinatario`, `numero_processo`, `fecho`, `remetente_nome`, `remetente_cargo` |
| `MEMORANDO` | **`numero`**, **`data`**, **`destinatario`**, **`remetente`**, **`assunto`**, **`corpo`** | — |
| `PRESTACAO_CONTAS` | **`periodo_inicio`**, **`periodo_fim`**, **`responsavel`**, **`despesas`**, `observacoes` | `instituicao`, `numero_termo`, `valor_repasse`, `total_despesas`, `saldo_final`, `metas_cumpridas` |

Os campos recomendados vêm dos documentos reais coletados e servem para modelos das
instituições ou para uma próxima versão dos modelos padrão.

## Anonimização

Todos os exemplos e casos de avaliação foram anonimizados conforme a LGPD (art. 5º, XI,
e art. 12) e a [Governança de dados e LGPD](../lgpd-governanca-dados.md):

| Dado original | Técnica | Exemplo |
| :--- | :--- | :--- |
| Órgãos, escolas e ONGs | Substituição por entidades fictícias | `Escola Municipal Exemplo Alpha`, `Associação Comunitária Exemplo Beta` |
| Pessoas | Nomes fictícios ou rótulos neutros | `Ana Paula Silva (fictício)`, `Falante 1` |
| CNPJ, CPF, matrícula, RG | Máscaras reservadas ou marcadores | `00.000.000/0001-00`, `[CPF_ANONIMIZADO]`, `MAT-0001` |
| Endereços, telefones e e-mails | Endereços fictícios e domínios reservados (RFC 2606) | `contato@escola-alpha.example` |
| Processos e notas fiscais | Numeração sintética | `Processo nº 00000.000000/2026-00`, `NF-e nº 000.101` |
| Dados sensíveis e de menores | Remoção completa | Descrições agregadas, como *turmas do 6º ao 9º ano* |

- [x] Nenhum nome real de servidor, cidadão, estudante, fornecedor ou instituição.
- [x] Nenhum CNPJ, CPF, telefone, e-mail, processo ou segredo real.
- [x] Falantes com rótulos neutros (*Falante 1*, *Falante 2*…) até serem renomeados.
- [x] Todo caso de avaliação testa que campos sem evidência ficam `PENDING` ou
  `AMBIGUOUS` — a IA nunca inventa valores.

## Como usar

- **Prompts:** as seções *Anatomia do documento* e *Regras de extração para a IA* de
  cada modelo orientam os prompts por tipo de documento.
- **Renderização:** os templates HTML com Jinja2 de cada modelo usam as mesmas chaves do
  `fields_schema` e servem de base para a exportação em DOCX e PDF.
- **Avaliação:** o formato dos casos e as métricas estão em
  [Avaliação da IA](evals/README.md).

## Referências

- Requisitos: RF-16, RF-20, RNF-12, RN-08, RN-17
- Issues: DOC-14, BE-13, BE-18, WK-06, WK-08, WK-10
