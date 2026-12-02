# Governança de Dados e Conformidade LGPD do DocFlow (`docs/lgpd-governanca-dados.md`)

Este documento consolida o mapeamento de dados pessoais tratados pelo **DocFlow**, a definição de papéis sob a Lei Geral de Proteção de Dados Pessoais (**Lei nº 13.709/2018 — LGPD**), as bases legais aplicáveis, a política de retenção e descarte, o inventário de subprocessadores (incluindo provedores de Inteligência Artificial em nuvem), o fluxo de atendimento aos direitos dos titulares e as salvaguardas técnicas e administrativas adotadas pela plataforma.

Ele atende à issue **`DOC-12`** e serve como referência direta para a implementação técnica de **`BE-21`** (Retenção e direitos do titular), **`WK-11`** (Tarefas agendadas de expiração/limpeza) e **`FE-16`** (Configurações da instituição, cotas e privacidade), bem como aos requisitos **`RF-30`**, **`RF-31`**, **`RNF-07`**, **`RN-13`**, **`RN-14`**, **`RN-15`** e **`RN-17`**.

> [!NOTE]
> **Documentos complementares desta entrega (`DOC-12`):**
> - [Rascunho da Política de Privacidade](./politica-de-privacidade.md)
> - [Rascunho dos Termos de Uso](./termos-de-uso.md)
> - [Requisitos do Produto (`RF-30`, `RF-31`, `RNF-07`, `RN-13` a `RN-17`)](./docflow_requisitos.md)
> - [Provedores de IA e Arquitetura de Interfaces](../apps/server/docs/provedores-ia.md)
> - [Estratégia de Multi-tenancy e Isolamento de Dados](../apps/server/docs/multi-tenancy.md)

---

## 1. Fluxo do Ciclo de Vida dos Dados Pessoais no DocFlow

O diagrama abaixo ilustra por onde os dados pessoais transitam desde o envio de uma gravação até a aprovação do documento oficial e o descarte por retenção:

```mermaid
flowchart LR
  User["Usuário da Instituição\n(Navegador HTTPS)"]
  CF["Cloudflare Tunnel\n(TLS em trânsito / WAF)"]
  Silo["Silo S3 On-Premise\n(media-raw / media-processed / documents)\nIsolado por institution_id"]
  API["API FastAPI\n(Auth JWT + RLS Multi-tenant)"]
  PG[("PostgreSQL 16\nDados + RLS + AuditLog")]
  Worker["Celery Workers\n(ffprobe + FFmpeg mono 16kHz)"]
  STT["Subprocessador STT\n(Deepgram Nova-3 / reserva)\nRecebe APENAS áudio"]
  LLM["Subprocessador LLM\n(Gemini 2.5 Flash / reserva)\nRecebe APENAS texto + schema"]
  Human["Revisão e Aprovação Humana\nObrigatória (RN-06 / RN-07)"]
  Retention["Rotina de Retenção / LGPD\n(Celery Beat WK-11 / RF-30 / RF-31)"]

  User -->|Upload multipart 50 MB| CF --> Silo
  User -->|Metadados + API REST| CF --> API
  API --> PG
  API -->|Presigned URL 15 min| Silo
  Silo --> Worker
  Worker -->|Valida duração <= 2h30\nExtrai áudio leve| STT
  STT -->|Transcrição + Falante 1..N| PG
  PG -->|Somente se ai_cloud_enabled=true| LLM
  LLM -->|Rascunho + Evidências + Pendentes| PG
  PG --> Human
  Human -->|Aprova / Exporta DOCX-PDF| Silo
  Retention -->|Exclui mídias expiradas\nMantém docs aprovados| Silo
  Retention --> PG
```

### Princípios de Privacy by Design adotados na arquitetura
1. **Minimização de mídia em trânsito externo (`RN-05` / `DOC-06`):** vídeos de até 10 GB **nunca** são enviados a provedores externos de IA. O worker local (`FFmpeg`) extrai apenas o áudio normalizado (mono, 16 kHz, ~70–150 MB) e apaga o arquivo temporário imediatamente após o job (`WK-04`).
2. **Proibição de inferência biométrica de voz (`RN-17`):** a diarização gera rótulos neutros (`Falante 1`, `Falante 2`, ...). O sistema **não** extrai nem armazena impressões vocais (*voiceprints*) para identificar pessoas automaticamente; apenas um humano pode renomear um falante.
3. **Sem decisão exclusivamente automatizada (`RN-06`, `RN-07`, `RN-08`):** a IA gera somente rascunhos (`DRAFT`), nunca inventa valores ausentes (campos sem evidência ficam `PENDING` e bloqueiam aprovação) e não emite documento oficial sem validação humana.
4. **Habilitação explícita de IA em nuvem (`RN-15`):** o envio de áudio/texto a provedores de IA externos depende da flag `Institution.ai_cloud_enabled = true`, controlada exclusivamente pelo administrador da instituição.
5. **Isolamento estrito multi-tenant (`RN-01`, `RNF-06`, `DOC-08`):** cadeia dupla de isolamento com coluna obrigatória `institution_id` no repositório base + **Row-Level Security (RLS)** forçado no PostgreSQL + prefixo `<institution_id>/` nos buckets do Silo S3.

---

## 2. Mapeamento de Dados Pessoais Tratados (ROPA — Art. 37 da LGPD)

### 2.1. Categorias de Titulares
- **Usuários da plataforma:** servidores públicos, assistentes administrativos, coordenadores, diretores, responsáveis de TI e colaboradores das instituições clientes (`ADMIN` e `EMPLOYEE`).
- **Participantes de reuniões gravadas:** integrantes internos ou terceiros (pais, docentes, conselheiros, cidadãos, parceiros, representantes de ONGs) presentes em vídeo/áudio ou mencionados nas discussões.
- **Terceiros citados nos registros:** pessoas físicas mencionadas oralmente na reunião ou incluídas nos campos de atas, ofícios e prestações de contas (ex.: responsáveis por encaminhamentos, beneficiários, alunos ou requerentes).
- **Representantes institucionais:** responsáveis legais, gestores e contatos cadastrais da instituição cliente.

### 2.2. Inventário Detalhado de Dados Pessoais

| Categoria de Dado | Exemplos Concretos no DocFlow | Entidade / Armazenamento | Dado Sensível? (Art. 5º, II) | Finalidade do Tratamento | Compartilhado com Subprocessador? |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Vídeo e imagem de participantes** | Gravações de reuniões em `mp4`, `mkv`, `mov`, `webm` (até 10 GB / 2h30), incluindo rosto, ambiente e telas compartilhadas | `Media` (metadados no PostgreSQL; objeto em `silo://media-raw/<institution_id>/...` e `media-processed/...`) | **Potencial / Incidental.** Não há reconhecimento facial (não é tratado como dado biométrico pelo DocFlow), mas a gravação pode revelar características sensíveis (saúde, religião, origem racial) | Armazenamento privado da reunião, pré-visualização sincronizada no editor (`RF-12`) e compressão sob demanda (`RF-08`) | **Não.** Permanece exclusivamente no Silo S3 on-premise (tráfego de upload/download passa cifrado via Cloudflare Tunnel) |
| **Voz e gravação de áudio** | Arquivos de áudio (`mp3`, `wav`, `m4a`, `flac`, `ogg`) e faixa de áudio extraída pelo FFmpeg (mono, 16 kHz) | `Media` (Silo S3) + disco temporário do worker `worker-ai` durante o job | **Não biométrico no sistema (`RN-17`).** O DocFlow não gera nem armazena *voiceprints* ou templates biométricos; diarização usa apenas rótulos neutros (`Falante N`) | Transcrição automática em `pt-BR` com marcação de tempo e separação de falantes (`RF-10`, `RF-11`) | **Sim** (somente se `ai_cloud_enabled = true`): enviado ao `TranscriptionProvider` (Deepgram Nova-3 ou substituto contratado) |
| **Nomes e dados cadastrais de usuários** | Nome completo, e-mail institucional, hash de senha (`Argon2id`), perfil (`ADMIN`/`EMPLOYEE`), status (`ACTIVE`/`INACTIVE`), data do último login | `User` (PostgreSQL) | Não | Autenticação, controle de acesso RBAC (`RF-02`, `RF-03`, `RF-04`), atribuição de autoria/validação (`RN-07`) e notificações por e-mail (`BE-24`) | **Parcial:** nome e e-mail enviados ao provedor SMTP apenas para e-mails transacionais (convite, recuperação de senha, validação) |
| **Dados cadastrais da instituição e contato** | Razão social/nome, tipo (`SCHOOL`, `PUBLIC_AGENCY`, `NGO`, `OTHER`), CNPJ, e-mail de contato, telefone, endereço | `Institution` (PostgreSQL) | Não (dados de PJ, podendo conter contato de representante PF) | Identificação do tenant (`RF-01`), gestão de conta, faturamento/cotas e configuração de retenção/IA (`RN-14`, `RN-15`, `RN-16`) | Apenas e-mail de contato para comunicações administrativas via SMTP |
| **Nomes de falantes e participantes** | Rótulos iniciais (`Falante 1`, `Falante 2`) e nomes reais atribuídos manualmente por humanos (`Speaker.name`), além de nomes/cargos extraídos em listas de participantes e responsáveis | `Speaker`, `DocumentVersion.extracted_fields` (PostgreSQL) | Não | Atribuição correta de falas na transcrição (`RF-11`), geração de atas/ofícios e rastreabilidade de deliberações | **Sim** (quando presentes no texto da transcrição ou contexto adicional enviados ao `LLMProvider`) |
| **Transcrições e histórico de edições** | Texto completo das falas com `start_ms`/`end_ms`, nível de confiança (`0.0–1.0`), correções humanas (`TranscriptEdit`) e arquivos exportados (`TXT`, `DOCX`, `SRT`, `VTT`) | `Transcript`, `TranscriptSegment`, `TranscriptEdit` (PostgreSQL) | **Incidental.** Depende do assunto discutido na reunião (pode conter dados de saúde, filiação sindical, opiniões políticas ou dados de crianças/adolescentes em escolas) | Revisão textual sincronizada (`RF-12`), fonte de evidências para geração documental (`RF-18`, `RF-20`) e exportação (`RF-13`) | **Sim** (somente se `ai_cloud_enabled = true`): texto da transcrição enviado ao `LLMProvider` (Gemini 2.5 Flash ou substituto) para extração/revisão |
| **Documentos administrativos e versões** | Conteúdo de Atas, Ofícios, Memorandos e Prestações de Contas, campos extraídos com citações/evidências, sugestões de revisão, justificativa de devolução (`RN-10`) e arquivos finais `.docx`/`.pdf` | `Document`, `DocumentVersion` (PostgreSQL) e `silo://documents/<institution_id>/...` | **Incidental**, conforme a natureza do documento institucional | Padronização, validação humana (`RF-24`, `RF-25`), histórico de versões (`RF-26`) e exportação oficial (`RF-23`) | **Sim** (durante geração, regeneração de seção `RF-21` ou revisão automática `RF-22` via `LLMProvider`); arquivos `.docx`/`.pdf` são gerados localmente (`python-docx`/LibreOffice) e ficam no Silo |
| **Metadados técnicos, segurança e auditoria** | Endereço IP (`AuditLog.ip_address`), `user_id`, ação executada (`LOGIN`, `UPLOAD`, `GENERATE`, `APPROVE`, `RETURN`, `EXPORT`, `DELETE`), entidade alvo, timestamp, `X-Request-ID`, tokens JWT/refresh, métricas de consumo (`Usage`) | `AuditLog`, `Job`, `Usage` (PostgreSQL), Redis (filas/rate-limit), Grafana Loki (logs estruturados sem conteúdo de transcrição) | Não | Trilha de auditoria imutável (`RF-27`, `RN-11`), prevenção a ataques/força bruta (`BE-05`), observabilidade (`RNF-13`), controle de cotas (`RN-16`) e cumprimento do Marco Civil da Internet | **Não** para logs internos (Loki on-premise). IP/cabeçalhos HTTP trafegam pela borda do Cloudflare Tunnel para entrega TLS/WAF |

### 2.3. Atenção Especial a Dados Sensíveis (Art. 11) e Crianças/Adolescentes (Art. 14)
Como o público prioritário do DocFlow inclui **escolas**, **secretarias municipais/estaduais** e **ONGs**, reuniões pedagógicas, conselhos de classe ou atendimentos comunitários podem mencionar incidentalmente:
- **Dados pessoais sensíveis (Art. 5º, II):** condições de saúde/laudos, origem racial/étnica, convicção religiosa, opinião política ou filiação sindical.
- **Dados de crianças e adolescentes (Art. 14):** nomes de estudantes, ocorrências escolares ou situação sociofamiliar.

**Diretrizes obrigatórias de mitigação:**
1. A **Instituição Controladora** deve orientar seus usuários a evitar o registro desnecessário de dados sensíveis ou de menores em reuniões destinadas a processamento em nuvem, aplicando o princípio da **minimização** (Art. 6º, III).
2. Caso a reunião envolva crianças/adolescentes ou dados sensíveis sob obrigação legal/política pública (ex.: conselho escolar previsto em norma educacional), a Instituição deve assegurar a **base legal específica** (Art. 11, II e Art. 14, § 1º — sempre no melhor interesse do menor), restringir o compartilhamento interno da mídia (`RN-13`) e configurar **prazo curto de retenção** (`retention_days`) para descarte rápido do vídeo/áudio após a aprovação da ata.
3. Os logs operacionais da aplicação (`Grafana Loki`) e eventos de `AuditLog` **nunca** devem gravar trechos de transcrição, conteúdo de documentos ou dados sensíveis — apenas identificadores (`UUID`), códigos de ação e metadados técnicos.

---

## 3. Papéis de Tratamento sob a LGPD (Controlador, Operador e Suboperadores)

A repartição de responsabilidades segue os artigos 5º (VI a VIII), 37, 39 e 42 da LGPD:

| Agente | Papel na LGPD | Escopo de Atuação | Responsabilidades Principais |
| :--- | :--- | :--- | :--- |
| **Instituição Cliente** *(Órgão Público, Escola, ONG ou Empresa)* | **Controladora** | Todos os dados pessoais contidos em mídias, transcrições, falantes, documentos institucionais, modelos próprios e gestão de seus usuários | - Definir a finalidade e a base legal de cada gravação e tratamento;<br>- Informar previamente os participantes sobre a gravação e eventual transcrição/processamento assistido por IA;<br>- Configurar `retention_days` (`RN-14`) e habilitar conscientemente `ai_cloud_enabled` (`RN-15`);<br>- Gerenciar permissões (`ADMIN`/`EMPLOYEE`) e compartilhamentos (`RN-13`);<br>- Atender como ponto primário às requisições dos titulares (Art. 18) e designar seu próprio Encarregado (DPO). |
| **DocFlow** *(Operadora da Plataforma SaaS)* | **Operadora** *(em relação aos dados do cliente)* | Execução técnica do SaaS: hospedagem, upload multipart, compressão, orquestração de transcrição/LLM sob instrução do cliente, editor, versionamento e exportação | - Tratar dados **estritamente conforme instruções** da Controladora (configurações do tenant e contrato/DPA);<br>- Não utilizar mídias, transcrições ou documentos de clientes para treinar modelos próprios ou de terceiros;<br>- Garantir isolamento multi-tenant (`institution_id` + RLS), segurança (Art. 46) e auditoria append-only (`RN-11`);<br>- Auxiliar a Controladora no atendimento a titulares (`RF-31`) e notificar incidentes de segurança em prazo ágil. |
| **DocFlow** *(Gestão do Negócio e Segurança)* | **Controladora Independente** *(escopo estrito)* | Dados cadastrais de faturamento/contrato da conta institucional, suporte técnico, segurança contra fraudes/abuso e logs legais de acesso à aplicação | - Cumprir obrigações fiscais, contábeis e o Art. 15 do Marco Civil da Internet (guarda de registros de acesso por 6 meses);<br>- Garantir transparência via Política de Privacidade e canal de Encarregado (DPO). |
| **Provedores de IA e Infraestrutura de Borda** *(Deepgram, Google Gemini, reservas, Cloudflare, SMTP)* | **Suboperadores (Subprocessadores)** | Transcrição de áudio (`TranscriptionProvider`), extração/revisão estruturada (`LLMProvider`), transporte TLS/WAF e envio de e-mails transacionais | - Contratados pela DocFlow mediante **Acordo de Processamento de Dados (DPA)** com cláusulas equivalentes de confidencialidade, segurança, *opt-out* de treinamento e salvaguardas de transferência internacional (Art. 33). |

### Encarregado pelo Tratamento de Dados Pessoais (DPO — Art. 41)
- A **DocFlow** manterá canal público e divulgado de forma clara na Política de Privacidade e no rodapé da aplicação web (`[dpo@dominio-a-definir.com.br]`) para comunicação com titulares, instituições controladoras e a **ANPD (Autoridade Nacional de Proteção de Dados)**.
- Cada **Instituição Controladora** (especialmente órgãos públicos, conforme Art. 23, III da LGPD) é responsável por indicar e publicar a identidade e contato do seu próprio Encarregado.

---

## 4. Bases Legais Aplicáveis (Art. 7º, Art. 11 e Art. 23 da LGPD)

Como o DocFlow atende tanto o **setor público** (secretarias, escolas municipais/estaduais, autarquias) quanto o **setor privado e terceiro setor** (ONGs, instituições de ensino privadas, empresas), a matriz abaixo diferencia as hipóteses legais pertinentes:

| Atividade de Tratamento | Base Legal — Setor Privado / ONGs | Base Legal — Administração Pública (Cap. IV / Art. 23) | Observações e Controles Técnicos |
| :--- | :--- | :--- | :--- |
| **Cadastro da instituição, criação de usuários e autenticação** (`RF-01` a `RF-04`) | **Execução de contrato** (Art. 7º, V) | **Execução de políticas públicas / competências legais** (Art. 7º, III c/c Art. 23) e **execução de contrato** (Art. 7º, V) | Senhas armazenadas exclusivamente com hash `Argon2id`; usuário inativo bloqueado imediatamente (`RN-04`). |
| **Upload, armazenamento e compressão de gravações de reuniões** (`RF-05` a `RF-08`) | **Execução de contrato** (Art. 7º, V), **cumprimento de obrigação legal/estatutária** (Art. 7º, II — ex.: atas obrigatórias) ou **legítimo interesse** (Art. 7º, IX, mediante LIA); **consentimento** (Art. 7º, I) para terceiros externos não vinculados | **Cumprimento de obrigação legal/regulatória** (Art. 7º, II) e **execução de políticas públicas / registro de atos administrativos** (Art. 7º, III e Art. 23) | Instituição Controladora deve exibir/comunicar aviso prévio de gravação aos participantes. Acesso restrito por `RN-13`. |
| **Transcrição de áudio e diarização neutra** (`RF-10`, `RF-11`) | Mesma base legal da gravação + **habilitação expressa de IA em nuvem** pela instituição (`RN-15`) | Mesma base legal do ato administrativo + atendimento ao Art. 23 (transparência e finalidade pública) + `RN-15` | Somente áudio é enviado (nunca vídeo). Diarização neutra (`Falante N`, `RN-17`) evita tratamento biométrico. |
| **Geração assistida e revisão de documentos por LLM** (`RF-18` a `RF-22`) | **Execução de contrato** (Art. 7º, V) / **obrigação legal** (Art. 7º, II) / **legítimo interesse** (Art. 7º, IX) | **Execução de políticas públicas** (Art. 7º, III) e **obrigação legal** (Art. 7º, II) | Sem decisão exclusivamente automatizada (Art. 20): sempre nasce em `DRAFT` (`RN-06`) e exige validação humana (`RN-07`, `RN-08`). |
| **Menção incidental a dados sensíveis ou de menores em reuniões** | **Art. 11, II, "a"** (obrigação legal), **"d"** (exercício regular de direitos) ou **Art. 11, I** (consentimento específico); para menores, **Art. 14** (melhor interesse e consentimento parental quando exigível) | **Art. 11, II, "a" e "b"** (obrigação legal e execução de políticas públicas previstas em lei/regulamento) + **Art. 14, § 1º** | Minimização rigorosa recomendada; retenção reduzida da mídia original (`RN-14`). |
| **Trilha de auditoria (`AuditLog`) e segurança da plataforma** (`RF-27`, `BE-05`, `BE-07`) | **Cumprimento de obrigação legal** (Art. 7º, II — Marco Civil da Internet, Art. 15) e **legítimo interesse / segurança** (Art. 7º, IX) | **Cumprimento de obrigação legal** (Art. 7º, II — LAI, controle interno/TCU/TCE, Marco Civil) | Registros append-only imutáveis (`RN-11`), restritos ao perfil `ADMIN` do respectivo tenant. |
| **Envio de e-mails transacionais** (`BE-24`) | **Execução de contrato** (Art. 7º, V) | **Execução de contrato / serviço público** (Art. 7º, III e V) | Apenas notificações operacionais (convite, reset de senha, documento para validar, job concluído). Sem fins de marketing. |

---

## 5. Política de Retenção, Eliminação e Backups (`RF-30`, `RN-14`, `BE-21`, `WK-11`)

Os dados pessoais são mantidos apenas pelo período estritamente necessário às finalidades informadas ou para cumprimento de obrigações legais/regulatórias (Art. 15 e Art. 16 da LGPD).

### 5.1. Tabela de Prazos de Retenção por Artefato

| Tipo de Dado / Artefato | Armazenamento | Prazo de Retenção Padrão | Configurável pela Instituição? | Mecanismo de Exclusão / Regra |
| :--- | :--- | :--- | :--- | :--- |
| **Uploads multipart incompletos / abortados** | `silo://media-raw/` + `Media (UPLOADING/ABORTED)` | **24 horas** | Não (higiene operacional fixa) | Regra *Lifecycle* `AbortIncompleteMultipartUpload` no Silo + tarefa agendada Celery Beat (`WK-11`, `DOC-09`). |
| **Arquivos temporários de extração/conversão** *(áudio 16 kHz / arquivos intermediários FFmpeg e LibreOffice)* | Disco local efêmero dos workers (`worker-ai`, `worker-cpu`) | **Imediato** (exclusão ao final ou cancelamento do job) | Não | Limpeza em bloco `finally` no worker (`WK-04`) + varredura periódica de temporários (`WK-11`). |
| **Mídias brutas e comprimidas** (`Media`) | `silo://media-raw/` e `silo://media-processed/` | **Padrão sugerido: 90 dias** *(recomendado 30 dias para reuniões com dados sensíveis/escolares)* | **Sim** (`Institution.retention_days`, via `PATCH /api/v1/institution` — `RN-14`) | Exclusão sob demanda (`DELETE /api/v1/media/{id}`, `RF-07`/`RF-30`) ou automática via rotina agendada (`BE-21`/`WK-11`) ao atingir `Media.expires_at`. Remove objeto do Silo e dados derivados. |
| **Transcrições, falantes e segmentos** (`Transcript`, `Speaker`, `TranscriptSegment`) | PostgreSQL | Acompanha o ciclo de retenção configurado para mídias/transcrições ou exclusão sob demanda (`RF-30`) | **Sim** (política de retenção da instituição) | Excluídos sob demanda ou por expiração configurada (`BE-21`). **Importante:** citações já consolidadas em versões de **Documentos Aprovados** permanecem preservadas conforme `RN-14`. |
| **Documentos aprovados e versões** (`Document`, `DocumentVersion`, `.docx`/`.pdf`) | PostgreSQL + `silo://documents/` | **Mantidos enquanto a conta estiver ativa** ou conforme tabela de temporalidade da instituição (`RN-14`) | **Sim** (gestão pela Controladora; exclusão sob demanda ou ao encerrar conta) | **Documentos aprovados permanecem** mesmo após a exclusão automática da mídia original (`RN-14`), assegurando fé pública, histórico institucional e prestação de contas. |
| **Contas de usuários inativos** (`User.status = INACTIVE`) | PostgreSQL | Enquanto a conta da instituição existir (para integridade de autoria, `RN-04`), salvo pedido válido de eliminação/anonimização | Gerenciado pelo `ADMIN` e via `RF-31` | Usuário inativo perde acesso imediato (`RN-04`); em caso de eliminação LGPD, aplica-se anonimização do nome/e-mail preservando integridade referencial de documentos aprovados quando houver obrigação legal (Art. 16, I). |
| **Trilha de auditoria (`AuditLog`)** | PostgreSQL (*append-only*) | **Mínimo 6 meses** (Marco Civil da Internet, Art. 15) e **até 5 anos** (governança, auditoria administrativa e exercício regular de direitos) | Não redutível abaixo do mínimo legal | Imutável durante a vigência (`RN-11`, `RNF-09`). Expurgo apenas após decurso do prazo legal/contratual ou encerramento definitivo do tenant respeitando guarda legal mínima. |
| **Logs operacionais de aplicação** | Grafana Loki (`silo://loki-data`) | **30 dias** (rotação automática) | Não | Não contêm conteúdo de transcrições, documentos nem senhas/tokens; apenas `request_id`, status HTTP, tempos e erros técnicos. |
| **Backups do banco de dados (`pg_dump`)** | Storage externo criptografado (`INF-10`) | **30 dias** (rotação diária) | Não | Dados excluídos em produção são removidos naturalmente dos backups na expiração do ciclo de rotação (até 30 dias). Caso haja restauração anterior à expiração, reaplica-se o log de solicitações de exclusão (`RF-31`). |
| **Encerramento de conta / rescisão da Instituição** | PostgreSQL + Silo S3 | **Janela de 30 dias** para exportação/portabilidade; eliminação definitiva em até **15 dias úteis** após o prazo | Controladora pode solicitar eliminação antecipada | Exclusão em cascata de todos os registros do `institution_id` e remoção dos prefixos nos buckets `media-raw`, `media-processed` e `documents`, ressalvados os registros mínimos de guarda legal (Art. 16, I). |

---

## 6. Inventário de Subprocessadores e Transferência Internacional

### 6.1. Subprocessadores de Inteligência Artificial e Infraestrutura

A tabela abaixo reflete exatamente a arquitetura definida em [`apps/server/docs/provedores-ia.md`](../apps/server/docs/provedores-ia.md), [`infra/docs/servidor.md`](../infra/docs/servidor.md) e [`docs/stack.md`](./stack.md):

| Subprocessador | Categoria / Papel | Dados Compartilhados | Treinamento de Modelos com Dados do Cliente? | Retenção no Subprocessador | Região de Processamento | Requisitos Contratuais (DPA / LGPD) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Deepgram (Nova-3)** *(Principal)* | `TranscriptionProvider` (Transcrição + diarização `pt-BR`) | **Somente áudio** extraído em mono 16 kHz (nunca vídeo) | **Não** (obrigatório *opt-out* contratual/conta configurada para não participar do *Model Improvement Program*) | Transiente durante a transcrição (zero/mínima retenção conforme configuração de conta e DPA) | EUA ou União Europeia (`api.eu.deepgram.com`) | DPA assinado, SOC2 Tipo 2, GDPR, Cláusulas-Padrão Contratuais (CPCs) |
| **Google Cloud / Gemini API (Gemini 2.5 Flash)** *(Principal)* | `LLMProvider` (Extração de campos com evidências e revisão textual) | Texto da transcrição, esquema do modelo (`fields_schema`) e contexto extra informado pelo usuário | **Não** (obrigatório uso em **modalidade paga Pay-as-you-go ou Google Cloud Vertex AI**; *free tier* proibido em produção) | Conforme termos pagos da API / Zero Data Retention quando via Vertex AI sob contrato | Global / EUA ou **Brasil (`southamerica-east1` — São Paulo via Vertex AI)** | DPA Google Cloud/LGPD, ISO 27001, SOC2, CPCs quando fora do Brasil |
| **AssemblyAI (Universal-2)** *(Reserva)* | `TranscriptionProvider` (Plano B) | Somente áudio extraído em mono 16 kHz | **Não** (por padrão na API) | Endpoint de deleção imediata após obtenção do resultado | EUA ou União Europeia (`api.eu.assemblyai.com`) | DPA assinado, SOC2 Tipo 2, CPCs |
| **Google Cloud Speech-to-Text V2 (Chirp 2)** *(Alternativa soberana)* | `TranscriptionProvider` (Opção para órgãos públicos com exigência de residência no Brasil) | Somente áudio extraído em mono 16 kHz | **Não** | Transiente / sem retenção persistente de áudio pelo serviço | **Brasil (`southamerica-east1` — São Paulo)** | Contrato LGPD nativo Google Cloud (sem transferência internacional) |
| **OpenAI (`gpt-4o-mini`)** *(Reserva)* | `LLMProvider` (Plano B) | Texto da transcrição e esquema do modelo | **Não** (API comercial não usa dados para treinamento) | Até 30 dias para monitoramento de abuso na API padrão, ou *Zero Data Retention (ZDR)* sob contrato | EUA / União Europeia | DPA OpenAI, SOC2 Tipo 2, CPCs |
| **Cloudflare (Cloudflare Tunnel / DNS / WAF)** | Infraestrutura de borda (TLS, DNS, proteção DDoS/WAF) | Tráfego HTTPS cifrado em trânsito (metadados HTTP, IP de origem) | N/A | Sem armazenamento persistente de mídias, transcrições ou documentos (proxy de passagem) | Rede Edge Global (incluindo PoPs no Brasil) | DPA Cloudflare, ISO 27001, SOC2 |
| **Provedor SMTP Transacional** *(configurado via Infisical)* | Mensageria (`BE-24`) | Nome, e-mail do destinatário, link temporário de ação e título do documento/notificação (nunca anexos ou transcrições) | N/A | Logs de entrega transacionais (normalmente 7 a 30 dias) | Conforme provedor SMTP contratado (preferência Brasil/EUA/UE com DPA) | DPA + TLS obrigatório (STARTTLS/SMTPS) |
| **Servidor On-Premise DocFlow** *(PostgreSQL, Redis, Silo S3, Workers, Loki)* | Infraestrutura principal operada diretamente pela DocFlow | Todos os dados persistentes da plataforma (vídeos, áudios, banco de dados, documentos, auditoria) | N/A | Conforme Seção 5 deste documento | **Brasil** (infraestrutura própria controlada pela DocFlow) | Hardening (`INF-05`/`INF-08`), acesso administrativo restrito à VPN Tailscale, RLS + prefixo S3 |

> [!IMPORTANT]
> **Regra de Produção para IA em Nuvem (`RN-15` e `DOC-06`):**
> 1. O *free tier* de qualquer provedor de IA é **estritamente proibido em ambiente de produção**, pois pode autorizar o uso de prompts/respostas para melhoria de modelos. Em produção, utilizar exclusivamente contas comerciais pagas com **DPA assinado** e *opt-out* de treinamento validado.
> 2. Nenhum dado é enviado a qualquer provedor externo de IA enquanto `Institution.ai_cloud_enabled` for `false`.
> 3. Qualquer inclusão ou substituição de subprocessador ativo será comunicada previamente às Instituições Controladoras com prazo mínimo de **30 dias** de antecedência.

### 6.2. Transferência Internacional de Dados (Art. 33 da LGPD e Resolução CD/ANPD nº 19/2024)
Quando a instituição habilita provedores de IA cuja região de processamento está localizada fora do Brasil (ex.: Deepgram nos EUA/UE ou Gemini global):
1. **Mecanismo jurídico:** a transferência internacional apoia-se no **Art. 33, II, "b"** da LGPD mediante adoção de **Cláusulas-Padrão Contratuais (CPCs)** aprovadas pela ANPD (Resolução CD/ANPD nº 19/2024) e DPAs com nível equivalente de proteção, além do **consentimento/autorização contratual da Controladora** (`RN-15`).
2. **Minimização antes da transferência:** apenas o áudio extraído (na transcrição) e o texto estritamente necessário (na geração/revisão) cruzam a fronteira, sempre sobre **TLS 1.2+**. Vídeos originais nunca deixam o servidor no Brasil.
3. **Alternativa de Residência Estrita no Brasil (Órgãos Públicos):** para instituições públicas sujeitas a normativas que vedam transferência internacional de dados (ex.: IN SGD/ME ou decretos estaduais/municipais específicos), a arquitetura desacoplada por interfaces (`DOC-06`) permite acionar exclusivamente **`Google Cloud Speech-to-Text V2`** + **`Google Vertex AI (Gemini 2.5 Flash)`** na região **`southamerica-east1` (São Paulo, Brasil)**.

---

## 7. Direitos dos Titulares e Fluxo Operacional (`RF-31`, `BE-21`, `FE-16`)

Nos termos dos **artigos 18 e 19 da LGPD**, todo titular de dados pessoais tem direito a solicitar:
1. **Confirmação** da existência de tratamento;
2. **Acesso** aos dados pessoais tratados;
3. **Correção** de dados incompletos, inexatos ou desatualizados (incluindo correção de nome de falante ou trecho transcrito);
4. **Anonimização, bloqueio ou eliminação** de dados desnecessários, excessivos ou tratados em desconformidade com a LGPD;
5. **Portabilidade** dos dados a outro fornecedor de serviço ou produto, observados os segredos comercial e industrial;
6. **Eliminação** dos dados pessoais tratados com fundamento no consentimento (exceto hipóteses de retenção legal do Art. 16);
7. **Informação** sobre entidades públicas e privadas com as quais houve uso compartilhado de dados (subprocessadores);
8. **Informação sobre a possibilidade de não fornecer consentimento** e sobre as consequências da negativa;
9. **Revogação do consentimento** (Art. 8º, § 5º);
10. **Revisão de decisões** tomadas unicamente com base em tratamento automatizado (Art. 20 — reforçando que no DocFlow a revisão humana já é etapa obrigatória antes de qualquer aprovação).

### 7.1. Fluxo de Atendimento (Controladora ↔ DocFlow)

```mermaid
sequenceDiagram
  autonumber
  participant Titular as Titular dos Dados
  participant Inst as Instituição Controladora (ADMIN / DPO)
  participant API as DocFlow API (BE-21 / RF-31)
  participant Aud as AuditLog (Append-only)

  Titular->>Inst: Solicita acesso, exportação, correção ou exclusão
  Inst->>Inst: Valida identidade do titular e verifica base legal / exceções (Art. 16)
  Inst->>API: POST /api/v1/lgpd/data-subject-requests (export ou delete)
  API->>API: Isola busca no institution_id (RLS) e executa exportação/exclusão/anonimização
  API->>Aud: Grava evento imutável da solicitação e conclusão
  API-->>Inst: Entrega pacote estruturado (JSON/ZIP) ou comprovante de eliminação
  Inst-->>Titular: Responde em formato simplificado (imediato) ou completo (até 15 dias — Art. 19)
```

- **Se o titular procurar diretamente a DocFlow** sobre dados controlados por uma Instituição Cliente, a DocFlow redirecionará a solicitação ao Encarregado (DPO) da respectiva Instituição em até **2 dias úteis**, salvo se a solicitação se referir a dados em que a própria DocFlow atua como Controladora.
- **Prazos de resposta (Art. 19):** confirmação/acesso simplificado de forma imediata; declaração clara e completa em até **15 (quinze) dias corridos** contados da data do requerimento validado.

---

## 8. Medidas Técnicas e Administrativas de Segurança (Art. 46 da LGPD)

O DocFlow implementa controles de segurança em profundidade compatíveis com os riscos do tratamento:

- **Isolamento multi-tenant (`DOC-08`, `BE-03`):** `institution_id` obrigatório em todas as tabelas de negócio + políticas de **Row-Level Security (RLS)** forçadas no PostgreSQL + isolamento por prefixo `<institution_id>/` nos buckets do Silo S3; acessos cruzados retornam `404 Not Found` sem vazar existência de recursos.
- **Criptografia em trânsito (`RNF-05`, `INF-07`, `INF-20`):** todo tráfego externo (`app.`, `api.`, `s3.`) ocorre exclusivamente via **HTTPS/TLS** gerenciado pela borda da Cloudflare sobre túnel *outbound-only* (`cloudflared`), sem portas de entrada abertas no roteador local.
- **Autenticação e controle de acesso (`RF-02`, `RF-04`, `BE-05`, `BE-06`):** senhas armazenadas exclusivamente como hash **Argon2id**, tokens JWT de acesso curtos (15 min) com *refresh token* rotacionado, *rate limiting* e bloqueio contra força bruta, RBAC por perfil (`ADMIN`/`EMPLOYEE`) e confidencialidade de mídias restrita a autor, administradores e compartilhados explícitos (`RN-13`).
- **Acesso temporário a mídias e documentos (`RNF-05`, `DOC-09`):** buckets privados no Silo S3; uploads e downloads ocorrem apenas via **URLs pré-assinadas temporárias** (expiração padrão de 15 minutos) emitidas após validação de tenant e permissão.
- **Gestão de segredos e hardening (`INF-03`, `INF-04`, `INF-05`, `INF-08`, `INF-13`):** política *Zero-Secret* no Git (verificada no CI por `gitleaks` e `trufflehog`), segredos injetados via **Infisical**, acesso administrativo ao servidor (SSH, Grafana, pgAdmin, Portainer) restrito à rede privada **Tailscale** com autenticação por chave SSH e firewall `UFW`.
- **Auditabilidade (`RF-27`, `RN-11`, `RNF-09`, `BE-07`):** trilha `AuditLog` imutável (*append-only* com bloqueio de `UPDATE`/`DELETE` em nível de banco e ORM).

---

## 9. Gestão de Incidentes de Segurança (Art. 48 da LGPD e Resolução CD/ANPD nº 15/2024)

Em caso de incidente de segurança que possa acarretar risco ou dano relevante aos titulares (acesso não autorizado, vazamento, perda ou alteração indevida de dados pessoais):

1. **Contenção e investigação imediata:** isolamento do componente afetado, revogação de credenciais/tokens via Infisical, preservação de evidências e logs (`AuditLog` / Grafana Loki) e avaliação de escopo (quais tenants, categorias de dados e titulares foram afetados).
2. **Notificação às Instituições Controladoras:** a DocFlow comunicará a Instituição afetada em até **24 horas** após a confirmação do incidente envolvendo seus dados, fornecendo descrição técnica, dados possivelmente impactados e medidas de contenção já adotadas.
3. **Comunicação à ANPD e aos Titulares (Resolução CD/ANPD nº 15/2024):**
   - Prazo legal de **3 (três) dias úteis** contados da ciência do incidente pela Controladora (ou pela DocFlow, quando Controladora) para comunicação formal à ANPD e aos titulares afetados;
   - Prazo complementar de até **20 (vinte) dias úteis** para envio de informações complementares caso a investigação ainda esteja em curso;
   - Registro interno obrigatório do incidente (mesmo quando não comunicado por ausência de risco relevante), mantido por no mínimo **5 (cinco) anos**.

---

## 10. Checklist de Aderência Técnica (Rastreabilidade para M4)

Este documento define os requisitos que devem ser verificados na entrega das issues dependentes:

- [x] **`BE-21`:** implementar job agendado de retenção (`Institution.retention_days` / `Media.expires_at`), trava efetiva de `Institution.ai_cloud_enabled` antes de qualquer chamada a `TranscriptionProvider`/`LLMProvider` (`RN-15`) e endpoint `POST /api/v1/lgpd/data-subject-requests` (`RF-31`). *Implementado com o flag `Institution.ai_processing_enabled` (nome adotado no código para `ai_cloud_enabled`), expiração calculada por `Media.created_at + retention_days` e a tarefa `docflow.tasks.io.purge_expired_media`, a ser agendada pela `WK-11`.*
- [ ] **`WK-11`:** configurar Celery Beat para limpeza de uploads abandonados (> 24h), arquivos temporários de workers e expiração automática de mídias/transcrições (`RN-14`).
- [ ] **`FE-16`:** disponibilizar no painel do Administrador a configuração de `retention_days`, habilitação explícita de provedores de IA em nuvem com aviso de subprocessadores, visualização de cotas e acionamento de solicitações de titulares (`RF-30`, `RF-31`), além de links visíveis para a [Política de Privacidade](./politica-de-privacidade.md) e os [Termos de Uso](./termos-de-uso.md).
- [ ] **Pré-produção jurídica/operacional:** preencher os campos entre colchetes (`[...]`) na Política de Privacidade e nos Termos de Uso, assinar DPAs comerciais com os provedores de IA ativos (Deepgram e Google Cloud/Gemini em plano pago com *opt-out* de treino) e formalizar a designação do Encarregado (DPO).
