# Modelo Real Anonimizado — Prestação de Contas (`PRESTACAO_CONTAS`)

> **Categoria no DocFlow (`system_key`):** `PRESTACAO_CONTAS` · **Requisitos:** `RF-16`, `RF-18`, `RF-19`, `RF-20`, `RN-08` · **Anonimização:** 100% sintética (LGPD).

## 1. Contexto e Base Normativa

O **Relatório de Prestação de Contas** é utilizado por ONGs, Associações de Pais e Mestres (APMs), conselhos escolares e secretarias gestoras para demonstrar a aplicação regular de recursos públicos ou privados em um período delimitado, servindo como base para aprovação pelo Conselho Fiscal e envio ao órgão concedente.

Este modelo consolida elementos recorrentes em prestações de contas reais no Brasil:
- **Lei nº 13.019/2014 (MROSC — Marco Regulatório das Organizações da Sociedade Civil):** relatório de execução do objeto e execução financeira de Termos de Fomento e Termos de Colaboração;
- **Programa Dinheiro Direto na Escola (PDDE / Resoluções CD/FNDE):** demonstrativo sintético e relação de pagamentos efetuados por unidades executoras escolares;
- **Boas práticas de controle interno:** conciliação entre repasses, total de despesas, saldo remanescente e registro explícito de ressalvas ou comprovantes pendentes.

---

## 2. Anatomia do Documento Real

| Bloco | Obrigatório? | Conteúdo Típico em Documentos Reais | Atenção Especial na Extração por IA |
| :--- | :---: | :--- | :--- |
| **Identificação da Entidade e Instrumento** | Sim | Nome da instituição/entidade, CNPJ, número do convênio/termo/programa | Preencher do cadastro do tenant + transcrição/contexto extra |
| **Período de Referência** | Sim | Data inicial (`periodo_inicio`) e data final (`periodo_fim`) | Converter referências faladas (*"primeiro trimestre de 2026"*) apenas se inequívocas; caso contrário marcar `AMBIGUOUS` |
| **Responsável pela Prestação** | Sim | Nome e cargo/função do responsável legal ou financeiro (tesoureiro/diretor) | Extrair somente com evidência explícita na transcrição ou contexto |
| **Resumo Financeiro** | Recomendado | Saldo anterior, repasses recebidos, rendimentos, total de despesas e saldo final | Jamais estimar ou arredondar valores ausentes |
| **Relação Analítica de Despesas** | Sim | Lista de itens contendo data, fornecedor/descrição, documento fiscal (NF/recibo) e valor | Se houver conflito entre dois valores citados na reunião, marcar como `AMBIGUOUS` e registrar a divergência |
| **Execução do Objeto / Metas** | Recomendado | Resumo das atividades/metas cumpridas com os recursos aplicados | Baseado exclusivamente no relato dos participantes |
| **Observações, Pendências e Ressalvas** | Opcional | Notas fiscais pendentes de assinatura, glosas preventivas, justificativas de saldo | Campo crítico para registrar alertas levantados pelo Conselho Fiscal |
| **Declaração e Assinaturas** | Sim | Termo de veracidade das informações, assinatura do responsável e parecer do Conselho Fiscal | Assinatura humana pós-aprovação (`RN-06`) |

---

## 3. Esquema de Campos (`fields_schema` — compatível com `BE-13`)

### 3.1. Campos Base (Ativos em `SYSTEM_DEFAULT_TEMPLATES["PRESTACAO_CONTAS"]`)

```json
[
  {
    "key": "periodo_inicio",
    "label": "Início do período",
    "type": "date",
    "required": true,
    "validation": { "min_date": "2020-01-01", "max_date": "2035-12-31" }
  },
  {
    "key": "periodo_fim",
    "label": "Fim do período",
    "type": "date",
    "required": true,
    "validation": { "min_date": "2020-01-01", "max_date": "2035-12-31" }
  },
  {
    "key": "responsavel",
    "label": "Responsável",
    "type": "text",
    "required": true,
    "validation": { "min_length": 3 }
  },
  {
    "key": "despesas",
    "label": "Despesas",
    "type": "list",
    "required": true,
    "validation": { "min_items": 1 }
  },
  {
    "key": "observacoes",
    "label": "Observações",
    "type": "text",
    "required": false
  }
]
```

### 3.2. Campos Estendidos Recomendados (Customização Institucional / Evolução)

```json
[
  { "key": "instituicao", "label": "Entidade / Instituição", "type": "text", "required": false },
  { "key": "numero_termo", "label": "Número do termo / convênio / programa", "type": "text", "required": false },
  { "key": "valor_repasse", "label": "Valor total de repasses no período", "type": "text", "required": false },
  { "key": "total_despesas", "label": "Total de despesas executadas", "type": "text", "required": false },
  { "key": "saldo_final", "label": "Saldo remanescente", "type": "text", "required": false },
  { "key": "metas_cumpridas", "label": "Metas e entregas realizadas", "type": "list", "required": false }
]
```

---

## 4. Template Estruturado (HTML / Jinja2)

Compatível com `TemplateBodyFormat.HTML` (`BE-13`) e renderização para DOCX/PDF (`WK-10`):

```html
<article class="docflow-prestacao-contas">
  <header>
    {% if instituicao %}<p><strong>{{ instituicao }}</strong></p>{% endif %}
    <h1>RELATÓRIO DE PRESTAÇÃO DE CONTAS</h1>
    {% if numero_termo %}<p><strong>Instrumento / Referência:</strong> {{ numero_termo }}</p>{% endif %}
    <p><strong>Período de referência:</strong> {{ periodo_inicio }} a {{ periodo_fim }}</p>
    <p><strong>Responsável:</strong> {{ responsavel }}</p>
  </header>

  {% if valor_repasse or total_despesas or saldo_final %}
  <section>
    <h2>1. Resumo Financeiro</h2>
    <ul>
      {% if valor_repasse %}<li><strong>Repasses no período:</strong> {{ valor_repasse }}</li>{% endif %}
      {% if total_despesas %}<li><strong>Total de despesas:</strong> {{ total_despesas }}</li>{% endif %}
      {% if saldo_final %}<li><strong>Saldo final:</strong> {{ saldo_final }}</li>{% endif %}
    </ul>
  </section>
  {% endif %}

  <section>
    <h2>2. Detalhamento de Despesas</h2>
    <ul>
      {% for item in despesas %}
      <li>{{ item }}</li>
      {% endfor %}
    </ul>
  </section>

  {% if metas_cumpridas %}
  <section>
    <h2>3. Execução do Objeto e Metas</h2>
    <ul>
      {% for meta in metas_cumpridas %}
      <li>{{ meta }}</li>
      {% endfor %}
    </ul>
  </section>
  {% endif %}

  {% if observacoes %}
  <section>
    <h2>4. Observações e Ressalvas</h2>
    <p>{{ observacoes }}</p>
  </section>
  {% endif %}

  <footer>
    <p>
      Declaramos, sob as penas da lei, que as informações acima refletem fielmente os
      registros contábeis e comprovantes fiscais mantidos sob guarda desta entidade.
    </p>
  </footer>
</article>
```

---

## 5. Exemplo Real Anonimizado

```markdown
ASSOCIAÇÃO COMUNITÁRIA EXEMPLO BETA
CNPJ: 00.000.000/0002-00 | Rua da Esperança, nº 45 — Município Exemplo/EX
E-mail: financeiro@associacao-beta.example

RELATÓRIO DE PRESTAÇÃO DE CONTAS — 1º TRIMESTRE/2026
Instrumento: Termo de Fomento nº 008/2026-SMAS (Oficinas Educativas no Contraturno)
Período de referência: 01/01/2026 a 31/03/2026
Responsável pela gestão: Patrícia Nogueira Santos (fictício) — Diretora Financeira

1. RESUMO FINANCEIRO DO PERÍODO
- Saldo anterior (em 31/12/2025): R$ 0,00
- Repasse recebido em 12/01/2026 (Parcela 1/4): R$ 15.000,00
- Total de despesas executadas no trimestre: R$ 11.450,00
- Saldo remanescente em conta específica (em 31/03/2026): R$ 3.550,00

2. DETALHAMENTO DAS DESPESAS
| Data | Documento Fiscal | Fornecedor (Anonimizado) | Descrição / Finalidade | Valor (R$) |
| :--- | :--- | :--- | :--- | ---: |
| 19/01/2026 | NF-e nº 000.101 | Papelaria Exemplo Ltda. | Kits de material escolar e papelaria para 60 participantes | 3.200,00 |
| 05/02/2026 | NFS-e nº 000.024 | Oficina Pedagógica Exemplo ME | Contratação de 2 oficineiros de reforço escolar (fev/2026) | 4.000,00 |
| 18/02/2026 | NF-e nº 000.312 | Distribuidora Alimentos Exemplo | Lanches para participantes das oficinas (fev–mar/2026) | 2.650,00 |
| 10/03/2026 | NF-e nº 000.409 | Informática Exemplo Comércio | Recarga de toners e manutenção preventiva de 2 impressoras | 1.600,00 |
| **TOTAL** | | | | **11.450,00** |

3. EXECUÇÃO DO OBJETO E METAS PACTUADAS
- Meta 1 (Atendimento no contraturno): 60 crianças e adolescentes matriculados e
  atendidos em 24 encontros presenciais entre fevereiro e março de 2026 (100% da meta
  trimestral).
- Meta 2 (Oficinas de leitura e reforço): entregues 60 kits pedagógicos individuais,
  com listas de presença arquivadas na secretaria da entidade.

4. OBSERVAÇÕES E RESSALVAS
- O saldo remanescente de R$ 3.550,00 permanece aplicado em conta vinculada para
  execução da programação de abril de 2026, conforme plano de trabalho aprovado.
- Pendência documental sinalizada pelo Conselho Fiscal: anexar o atesto assinado de
  recebimento no verso da NF-e nº 000.409 (manutenção das impressoras) antes do
  protocolo final junto à Secretaria Municipal de Assistência Social.

5. DECLARAÇÃO E ASSINATURAS
Declaramos que a aplicação dos recursos observou estritamente o plano de trabalho
aprovado e que todos os comprovantes originais permanecem arquivados à disposição dos
órgãos de controle.

Município Exemplo/EX, 06 de abril de 2026.

_____________________________________________
Patrícia Nogueira Santos (fictício) — Diretora Financeira

_____________________________________________
Eduardo Ramos Oliveira (fictício) — Presidente do Conselho Fiscal
```

---

## 6. Regras de Extração para IA (`WK-06` / `RN-08` / `RF-20`)

1. **Rigor numérico absoluto (`RN-08`):** valores financeiros, números de notas fiscais e datas de pagamento **nunca** podem ser inferidos ou arredondados. Se o valor de uma despesa não for dito com clareza, marcar o campo ou item como pendente/ambíguo.
2. **Sinalização de inconsistências (`RF-19` / `RF-22`):** quando dois falantes mencionarem valores conflitantes para a mesma despesa (ou quando a soma falada não bater com os itens listados), marcar `despesas` como `AMBIGUOUS` (com `ambiguity_reason` explícito citando ambos os trechos) e registrar o alerta para revisão humana.
3. **Validação de intervalo de datas:** assegurar que `periodo_inicio <= periodo_fim` em formato ISO `YYYY-MM-DD`, conforme `validate_fields_schema` em `apps/server/src/docflow/domain/templates.py`.
4. **Preservação de ressalvas:** qualquer menção a recibo faltante, nota sem atesto ou divergência bancária deve ser capturada em `observacoes` com a respectiva evidência na transcrição (`RF-20`).
