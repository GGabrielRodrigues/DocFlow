# Ata de reunião

O modelo de ata de reunião do DocFlow: para que serve, a estrutura de uma ata real, os campos, o template HTML, um exemplo anonimizado e as regras que a IA segue ao preencher.

> [!NOTE]
> Código no sistema (`system_key`): `ATA`. Todos os nomes, números e instituições do exemplo são fictícios.

## Contexto

A **Ata de Reunião** é o documento formal mais frequente no público prioritário do DocFlow — escolas (reuniões pedagógicas, conselhos escolares, APMs), secretarias e órgãos públicos (comissões, câmaras técnicas, grupos de trabalho) e ONGs (assembleias e reuniões de diretoria).

Sua função institucional é registrar de forma fidedigna, impessoal e auditável:
- Quando, onde e com quem a reunião ocorreu;
- Quais assuntos constaram na ordem do dia (pauta);
- Quais decisões foram deliberadas, com responsáveis e prazos definidos;
- Quais pontos ficaram pendentes para deliberação futura.

## Anatomia do documento

| Bloco | Obrigatório? | Conteúdo Típico em Documentos Reais | Origem Esperada na Transcrição |
| :--- | :---: | :--- | :--- |
| **Cabeçalho Institucional** | Sim | Nome do órgão/escola/ONG, unidade administrativa e título (`ATA Nº XX/AAAA`) | Dados do tenant (`Institution`) + contexto extra (número sequencial raramente é falado) |
| **Abertura Formal** | Sim | Data por extenso, horário de início, local (presencial ou videoconferência) e verificação de quórum | Fala inicial da presidência/coordenação da reunião |
| **Lista de Participantes** | Sim | Nome completo e cargo/função dos presentes (e justificativa de ausências, se houver) | Chamada inicial, apresentações e falantes renomeados |
| **Pauta (Ordem do Dia)** | Sim | Relação objetiva dos itens previstos para discussão | Leitura da pauta no início da reunião ou contexto adicional |
| **Relato e Deliberações** | Sim | Decisões aprovadas por consenso ou votação, indicando explicitamente **o quê**, **quem** e **até quando** | Discussão principal e falas de conclusão de cada item |
| **Encaminhamentos e Prazos** | Recomendado | Lista consolidada de ações pós-reunião com responsável e data-limite | Trechos finais de fechamento de cada ponto de pauta |
| **Encerramento e Assinaturas** | Sim | Horário de término, fórmula de lavratura ("Nada mais havendo a tratar...") e bloco de assinatura dos presentes | Fala de encerramento + cadastro institucional |

## Campos

### Campos do modelo padrão

Os campos definidos em `SYSTEM_DEFAULT_TEMPLATES`, em `domain/templates.py`:

```json
[
  {
    "key": "data_reuniao",
    "label": "Data da reunião",
    "type": "date",
    "required": true
  },
  {
    "key": "participantes",
    "label": "Participantes",
    "type": "list",
    "required": true,
    "validation": {
      "min_items": 1
    }
  },
  {
    "key": "pauta",
    "label": "Pauta",
    "type": "text",
    "required": true
  },
  {
    "key": "deliberacoes",
    "label": "Deliberações",
    "type": "list",
    "required": true,
    "validation": {
      "min_items": 1
    }
  },
  {
    "key": "responsaveis",
    "label": "Responsáveis",
    "type": "list",
    "required": false
  },
  {
    "key": "prazos",
    "label": "Prazos",
    "type": "list",
    "required": false
  },
  {
    "key": "encaminhamentos",
    "label": "Encaminhamentos",
    "type": "list",
    "required": false
  }
]
```

Regras de `validation` (`min_length`, `min_date`, `pattern`…) podem ser acrescentadas num modelo da instituição.

### Campos recomendados para evolução

Todos os campos abaixo seguem estritamente os tipos aceitos por `validate_fields_schema` (`text`, `date`, `list`):

```json
[
  { "key": "numero_ata", "label": "Número da ata", "type": "text", "required": false },
  { "key": "instituicao", "label": "Instituição / Órgão", "type": "text", "required": false },
  { "key": "local_reuniao", "label": "Local ou modalidade", "type": "text", "required": false },
  { "key": "horario_inicio", "label": "Horário de início", "type": "text", "required": false, "validation": { "pattern": "^\\d{2}:\\d{2}$" } },
  { "key": "horario_termino", "label": "Horário de término", "type": "text", "required": false, "validation": { "pattern": "^\\d{2}:\\d{2}$" } },
  { "key": "responsavel_lavratura", "label": "Responsável pela lavratura", "type": "text", "required": false }
]
```

## Template HTML

Compatível com `TemplateBodyFormat.HTML` e renderização para DOCX/PDF:

```html
<article class="docflow-ata">
  <header>
    {% if instituicao %}<p><strong>{{ instituicao }}</strong></p>{% endif %}
    <h1>ATA DE REUNIÃO{% if numero_ata %} Nº {{ numero_ata }}{% endif %}</h1>
    <p>
      <strong>Data:</strong> {{ data_reuniao }}
      {% if horario_inicio %} | <strong>Início:</strong> {{ horario_inicio }}{% endif %}
      {% if horario_termino %} | <strong>Término:</strong> {{ horario_termino }}{% endif %}
      {% if local_reuniao %} | <strong>Local:</strong> {{ local_reuniao }}{% endif %}
    </p>
  </header>

  <section>
    <h2>1. Participantes</h2>
    <ul>
      {% for participante in participantes %}
      <li>{{ participante }}</li>
      {% endfor %}
    </ul>
  </section>

  <section>
    <h2>2. Pauta</h2>
    <p>{{ pauta }}</p>
  </section>

  <section>
    <h2>3. Deliberações</h2>
    <ol>
      {% for item in deliberacoes %}
      <li>{{ item }}</li>
      {% endfor %}
    </ol>
  </section>

  {% if encaminhamentos %}
  <section>
    <h2>4. Encaminhamentos e Prazos</h2>
    <ul>
      {% for acao in encaminhamentos %}
      <li>{{ acao }}</li>
      {% endfor %}
    </ul>
  </section>
  {% endif %}

  <footer>
    <p>
      Nada mais havendo a tratar, encerrou-se a reunião, lavrando-se a presente ata que,
      após lida e aprovada, segue assinada pelos participantes.
    </p>
    {% if responsavel_lavratura %}
    <p><strong>Lavrada por:</strong> {{ responsavel_lavratura }}</p>
    {% endif %}
  </footer>
</article>
```

## Exemplo anonimizado

```markdown
ESCOLA MUNICIPAL EXEMPLO ALPHA
CONSELHO ESCOLAR — MUNICÍPIO EXEMPLO/EX
CNPJ: 00.000.000/0001-00

ATA Nº 04/2026 — REUNIÃO ORDINÁRIA DO CONSELHO ESCOLAR

Aos quatorze dias do mês de abril do ano de dois mil e vinte e seis (14/04/2026), às
09h00, na Sala de Reuniões da Escola Municipal Exemplo Alpha, localizada na Rua das
Flores, nº 100, Centro, Município Exemplo/EX, reuniram-se em sessão ordinária os
membros do Conselho Escolar, sob a presidência da Diretora Ana Paula Silva (fictício),
verificado o quórum regimental.

1. PARTICIPANTES
- Ana Paula Silva (fictício) — Diretora Escolar (Presidente do Conselho)
- Carlos Eduardo Mendes (fictício) — Coordenador Pedagógico
- Fernanda Oliveira Costa (fictício) — Representante dos Docentes
- Roberto Almeida Souza (fictício) — Representante dos Pais e Responsáveis (Tesoureiro)
- Juliana Pereira Lima (fictício) — Secretária Escolar (Responsável pela lavratura)

2. PAUTA (ORDEM DO DIA)
a) Revisão do calendário de avaliações do 2º bimestre letivo;
b) Levantamento de prioridades de manutenção preventiva da cobertura e rede elétrica;
c) Programação da aplicação dos recursos da 1ª parcela do PDDE 2026;
d) Informes gerais sobre a reunião de pais e responsáveis.

3. DELIBERAÇÕES
3.1. Aprovado por unanimidade o calendário de avaliações do 2º bimestre, com início
em 18/05/2026 e conselho de classe previsto para 29/05/2026, cabendo à Coordenação
Pedagógica divulgar o cronograma às famílias até 24/04/2026.
3.2. Deliberou-se pelo encaminhamento imediato de ofício à Secretaria Municipal de
Educação solicitando vistoria técnica da cobertura da ala norte e revisão do quadro
elétrico das salas 04 a 08, em razão das infiltrações registradas após as chuvas de
março.
3.3. Aprovada a priorização dos recursos de custeio do PDDE 2026 para aquisição de
materiais pedagógicos e pequenos reparos hidráulicos, condicionada à apresentação de
três orçamentos formais por item pelo Tesoureiro até 30/04/2026.
3.4. Definida a data de 08/05/2026, às 18h30, para a reunião geral de pais e
responsáveis, com envio prévio de comunicado escrito e digital pela Secretaria Escolar.

4. ENCAMINHAMENTOS E PRAZOS
- Carlos Eduardo Mendes (fictício): publicar o calendário avaliativo do 2º bimestre
  até 24/04/2026.
- Ana Paula Silva (fictício) e Juliana Pereira Lima (fictício): protocolar ofício de
  solicitação de vistoria técnica junto à Secretaria Municipal de Educação até 17/04/2026.
- Roberto Almeida Souza (fictício): consolidar as três cotações de materiais pedagógicos
  e reparos hidráulicos para deliberação na reunião extraordinária de 04/05/2026.

5. ENCERRAMENTO
Nada mais havendo a tratar, a Presidente declarou encerrada a reunião às 10h25. Eu,
Juliana Pereira Lima (fictício), lavrei a presente ata que, depois de lida e aprovada,
vai assinada por mim e pelos demais membros presentes.

Município Exemplo/EX, 14 de abril de 2026.

_____________________________________________
Ana Paula Silva (fictício) — Diretora Escolar

_____________________________________________
Carlos Eduardo Mendes (fictício) — Coordenador Pedagógico

_____________________________________________
Fernanda Oliveira Costa (fictício) — Representante dos Docentes

_____________________________________________
Roberto Almeida Souza (fictício) — Representante dos Pais e Responsáveis

_____________________________________________
Juliana Pereira Lima (fictício) — Secretária Escolar
```

## Regras de extração para a IA

1. **Nunca inferir nomes a partir da voz:** se o falante não foi renomeado pelo usuário nem se apresentou verbalmente na transcrição, registrar o rótulo neutro (`"Falante 2"`) ou marcar `participantes` como `AMBIGUOUS` se a identidade for indispensável.
2. **Distinguir discussão de deliberação:** propostas apenas sugeridas e rejeitadas ou adiadas **não** devem constar como decisões aprovadas em `deliberacoes`; quando adiadas, registrar explicitamente que ficaram pendentes de decisão.
3. **Datas e números ausentes:** se `data_reuniao` não for dita na gravação nem informada em `additional_context`, retornar `value: null`, `status: "PENDING"` e `missing_reason` claro — **jamais** assumir a data atual do servidor.
4. **Rastreabilidade obrigatória:** cada item de `deliberacoes` e `participantes` deve referenciar os `segment_id` e intervalos `start_ms`–`end_ms` da transcrição que comprovam a extração.

## Referências

- Requisitos e issues: BE-13, RF-11, RF-16, RF-18, RF-19, RF-20, RN-08, RN-17, WK-06, WK-10
