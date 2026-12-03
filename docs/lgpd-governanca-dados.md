# Governança de dados e LGPD

Como o DocFlow trata dados pessoais sob a Lei Geral de Proteção de Dados (Lei nº
13.709/2018): que dados existem, quem responde por eles, as bases legais, os prazos de
retenção, os subprocessadores, o atendimento aos titulares e as medidas de segurança.
Serve de referência para o produto, para a operação e para os textos jurídicos.

> [!NOTE]
> A [Política de Privacidade](politica-de-privacidade.md) e os
> [Termos de Uso](termos-de-uso.md) são rascunhos derivados deste documento e não
> entram no hub de documentação. Veja também [Provedores de IA](../apps/server/docs/provedores-ia.md)
> e [Multi-tenancy](../apps/server/docs/multi-tenancy.md).

## O caminho dos dados

```mermaid
flowchart LR
  U["Usuário<br/>navegador"] -->|HTTPS| CF["Cloudflare Tunnel"]
  CF -->|envio em partes| SL["Silo<br/>separado por instituição"]
  CF --> API["API<br/>token + RLS"]
  API --> PG[("PostgreSQL<br/>dados e auditoria")]
  SL --> WK["Workers<br/>FFmpeg extrai o áudio"]
  WK -->|só áudio, com consentimento| STT["Deepgram"]
  STT -->|transcrição| PG
  PG -->|só texto, com consentimento| LLM["Gemini"]
  LLM -->|rascunho com evidências| PG
  PG --> H["Revisão e aprovação humana"]
  H -->|exportação DOCX/PDF| SL
  R["Rotina de retenção"] -->|apaga mídias vencidas| SL
```

### Privacidade desde a concepção

1. **O vídeo não sai do servidor.** Para transcrever, o worker extrai só o áudio, em
   FLAC mono 16 kHz, num arquivo temporário apagado ao fim do job. Só esse áudio vai
   ao provedor.
2. **Nada de biometria de voz.** A diarização produz rótulos neutros (*Falante 1*,
   *Falante 2*…). O sistema não gera nem guarda impressões vocais; só uma pessoa pode
   renomear um falante.
3. **Nenhuma decisão só automatizada.** A IA gera rascunhos, nunca inventa valores —
   campo sem evidência fica pendente e bloqueia a aprovação — e nenhum documento é
   emitido sem validação humana.
4. **IA em nuvem só com consentimento.** Nada é enviado a provedor de IA enquanto
   `ai_processing_enabled` estiver desligado na instituição; só o administrador liga.
5. **Isolamento entre instituições.** `institution_id` obrigatório, Row-Level Security
   no PostgreSQL e prefixo da instituição em todas as chaves do Silo.

## Dados pessoais tratados

### Titulares

- **Usuários da plataforma:** servidores, assistentes administrativos, coordenadores,
  diretores e equipe de TI das instituições clientes.
- **Participantes das reuniões gravadas:** pessoas internas ou externas — pais,
  docentes, conselheiros, cidadãos, parceiros — que aparecem ou falam na gravação.
- **Terceiros citados:** pessoas mencionadas na reunião ou nos campos de atas, ofícios
  e prestações de contas, como responsáveis, beneficiários, alunos e requerentes.
- **Representantes da instituição:** responsáveis legais e contatos do cadastro.

### Inventário

| Dado | Exemplos | Onde fica | Sensível? | Finalidade | Vai a subprocessador? |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Vídeo e imagem | Gravações em `mp4`, `mkv`, `mov`, `webm`, com rosto, ambiente e telas | `media` (banco) e bucket `media-raw` | Incidentalmente: não há reconhecimento facial, mas a gravação pode revelar saúde, religião ou origem racial | Guardar a reunião, exibir no editor, comprimir | **Não** |
| Voz e áudio | `mp3`, `wav`, `m4a`, `flac`, `ogg` e o áudio extraído | Bucket `media-raw` e disco temporário do worker `ai` | Não é tratado como biométrico | Transcrever com tempos e falantes | **Sim**, se houver consentimento: provedor de transcrição |
| Cadastro de usuários | Nome, e-mail, hash da senha, perfil, situação | `users` | Não | Autenticação, controle de acesso, autoria, e-mails | Só nome e e-mail, ao provedor de e-mail |
| Cadastro da instituição | Nome, tipo, CNPJ, e-mail, telefone, endereço | `institutions` | Não (pessoa jurídica, podendo conter contato de pessoa física) | Identificar a instituição, cotas, retenção e IA | Só o e-mail, ao provedor de e-mail |
| Nomes de falantes e participantes | Rótulos neutros, nomes reais dados por pessoas, listas de participantes | `speakers` e `document_versions.extracted_fields` | Não | Atribuir as falas e gerar documentos | **Sim**, quando estão no texto enviado ao LLM |
| Transcrições e edições | Texto das falas com tempos e confiança, correções, exportações | `transcripts`, `transcript_segments`, `transcript_edits` | Incidentalmente, conforme o assunto (saúde, sindicato, política, crianças) | Revisão, evidências e exportação | **Sim**, se houver consentimento: texto ao LLM |
| Documentos e versões | Atas, ofícios, memorandos e prestações de contas, campos com evidências, justificativas de devolução, DOCX e PDF | `documents`, `document_versions` e bucket `documents` | Incidentalmente | Padronização, validação, histórico e exportação | **Sim**, na geração, regeneração e revisão; DOCX e PDF são gerados no servidor |
| Metadados técnicos e auditoria | IP, usuário, ação (`media.deleted`, `document.exported`…), recurso, data, `X-Request-ID`, tokens, consumo | `audit_logs`, `jobs`, `usage_records`, Redis, Loki | Não | Auditoria, segurança, observabilidade, cotas, Marco Civil da Internet | **Não**; o tráfego HTTP passa pela Cloudflare |

### Dados sensíveis e de crianças e adolescentes

O público do DocFlow inclui escolas, secretarias e ONGs. Conselhos de classe,
reuniões pedagógicas e atendimentos podem mencionar dados sensíveis (art. 5º, II —
saúde, origem racial, religião, opinião política, filiação sindical) e dados de
crianças e adolescentes (art. 14).

1. A instituição deve orientar os usuários a evitar dados sensíveis ou de menores
   desnecessários em reuniões processadas por IA (minimização, art. 6º, III).
2. Quando a reunião envolver esses dados por obrigação legal ou política pública, a
   instituição deve garantir a base legal específica (art. 11, II, e art. 14, § 1º),
   restringir o compartilhamento da mídia e usar um `retention_days` curto.
3. Logs da aplicação e eventos de auditoria nunca gravam trechos de transcrição,
   conteúdo de documentos ou dados sensíveis — só identificadores, ações e metadados.

## Papéis no tratamento

| Agente | Papel | Escopo | Responsabilidades |
| :--- | :--- | :--- | :--- |
| Instituição cliente | Controladora | Mídias, transcrições, falantes, documentos, modelos e usuários dela | Definir finalidade e base legal; avisar os participantes da gravação e do uso de IA; configurar retenção e consentimento de IA; gerir perfis e compartilhamentos; atender os titulares e indicar o próprio encarregado |
| DocFlow, como plataforma | Operadora | Hospedagem, envio, compressão, transcrição e geração sob instrução do cliente, edição, versões e exportação | Tratar os dados só conforme as instruções e o contrato; não treinar modelos com dados de clientes; garantir isolamento, segurança e auditoria; apoiar o atendimento aos titulares; comunicar incidentes |
| DocFlow, como empresa | Controladora independente, em escopo restrito | Cadastro comercial, suporte, prevenção a fraude e registros de acesso | Obrigações fiscais e o art. 15 do Marco Civil (registros de acesso por 6 meses); canal do encarregado |
| Provedores de IA, Cloudflare e e-mail | Suboperadores | Transcrição, geração e revisão, transporte TLS e e-mails transacionais | Contratados com acordo de processamento de dados (DPA): confidencialidade, segurança, exclusão de treino e salvaguardas de transferência internacional |

**Encarregado (art. 41).** O DocFlow mantém um canal público na Política de
Privacidade e no rodapé da aplicação (`[dpo@dominio-a-definir.com.br]`) para
titulares, instituições e ANPD. Cada instituição — em especial órgãos públicos, pelo
art. 23, III — indica e publica o próprio encarregado.

## Bases legais

| Atividade | Setor privado e ONGs | Administração pública | Controles |
| :--- | :--- | :--- | :--- |
| Cadastro, usuários e autenticação | Execução de contrato (art. 7º, V) | Execução de políticas públicas (art. 7º, III, c/c art. 23) e de contrato | Senhas só como hash; usuário inativo perde o acesso na hora |
| Envio, guarda e compressão das gravações | Execução de contrato, obrigação legal ou estatutária (art. 7º, II — atas obrigatórias) ou legítimo interesse (art. 7º, IX, com teste de balanceamento); consentimento para terceiros externos | Obrigação legal (art. 7º, II) e registro de atos administrativos (art. 7º, III, e art. 23) | Aviso prévio de gravação pela instituição; acesso só do autor, administradores e compartilhados |
| Transcrição e diarização neutra | A base da gravação, mais o consentimento de IA da instituição | A base do ato administrativo, mais a transparência e finalidade pública do art. 23 | Só áudio sai do servidor; rótulos neutros evitam biometria |
| Geração e revisão por LLM | Execução de contrato, obrigação legal ou legítimo interesse | Execução de políticas públicas e obrigação legal | Sem decisão só automatizada (art. 20): tudo nasce rascunho e passa por validação humana |
| Menção incidental a dados sensíveis ou de menores | Art. 11, II, "a" (obrigação legal) ou "d" (exercício de direitos), ou art. 11, I (consentimento específico); para menores, art. 14 | Art. 11, II, "a" e "b", e art. 14, § 1º | Minimização e retenção curta da mídia |
| Auditoria e segurança | Obrigação legal (Marco Civil, art. 15) e legítimo interesse | Obrigação legal (LAI, controle interno, tribunais de contas, Marco Civil) | Registros imutáveis, visíveis só ao `ADMIN` da instituição |
| E-mails transacionais | Execução de contrato | Execução de contrato ou serviço público | Só avisos operacionais — convite, senha, validação, job concluído —, sem marketing |

## Retenção e eliminação

Os dados ficam só pelo tempo necessário à finalidade ou a uma obrigação legal (arts.
15 e 16).

| Dado | Onde | Prazo | Configurável? | Como é eliminado |
| :--- | :--- | :--- | :--- | :--- |
| Envios incompletos ou abandonados | Silo e `media_upload_sessions` | 24 horas | Não | Tarefa agendada aborta o upload no Silo e marca a mídia como `FAILED` |
| Arquivos temporários (áudio extraído, intermediários do FFmpeg e do LibreOffice) | Disco dos workers | Até o fim do job | Não | Apagados ao fim ou no cancelamento do job; uma varredura diária remove sobras com mais de 24 horas |
| Mídias originais e comprimidas | Bucket `media-raw` | Padrão de 90 dias; recomendado 30 para reuniões com dados sensíveis ou escolares | **Sim**, `retention_days` (7 a 3650) | Exclusão sob demanda ou pela rotina de retenção, quando a mídia passa de `created_at + retention_days`. Apaga os arquivos e os dados derivados |
| Transcrições, falantes e trechos | PostgreSQL | Acompanham a mídia | **Sim**, com a mídia | Apagados junto com a mídia. As citações já gravadas nas versões de documentos permanecem |
| Documentos e versões, DOCX e PDF | PostgreSQL e bucket `documents` | Enquanto a conta existir ou pela tabela de temporalidade da instituição | Pela controladora | Permanecem depois que a mídia de origem é apagada, para preservar o histórico institucional |
| Usuários inativos | PostgreSQL | Enquanto a instituição existir, para preservar a autoria | Pelo `ADMIN` e por pedido de titular | Anonimização: nome, e-mail e senha substituídos, autoria preservada (art. 16, I) |
| Auditoria | `audit_logs`, só inserção | Mínimo de 6 meses (Marco Civil) e até 5 anos | Não abaixo do mínimo legal | Imutável enquanto vigente; expurgo só após o prazo |
| Logs da aplicação | Loki, bucket `loki-data` | 30 dias | Não | Rotação automática; não contêm transcrições, documentos, senhas ou tokens |
| Backups do banco | Destino externo criptografado | 30 dias | Não | Expiram com a rotação; numa restauração, os pedidos de exclusão são reaplicados |
| Encerramento da conta | PostgreSQL e Silo | 30 dias para exportar; eliminação em até 15 dias úteis depois | A controladora pode antecipar | Exclusão de todos os registros da instituição e dos prefixos nos buckets, salvo a guarda legal mínima |

> [!WARNING]
> Duas garantias desta tabela ainda não valem em produção:
>
> - A retenção de mídias, a limpeza de envios abandonados e a varredura de temporários
>   são tarefas do Celery Beat, que ainda não tem contêiner em produção (veja o
>   [Catálogo de módulos](../infra/docs/catalogo-modulos.md#uma-imagem-quatro-contêineres)).
> - O backup diário do banco não é automatizado pelo repositório: o
>   [Runbook](runbook-operacao.md) descreve o procedimento manual.

## Subprocessadores e transferência internacional

| Subprocessador | Papel | Dados enviados | Usa os dados para treino? | Retenção no fornecedor | Região | Contrato |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Deepgram (Nova-3) — **em uso** | Transcrição e diarização | Só o áudio extraído | Não, com a conta fora do programa de melhoria de modelos | Transitória, conforme a conta e o DPA | EUA ou UE | DPA, SOC 2 Tipo 2, cláusulas-padrão |
| Google Gemini — **em uso** | Geração e revisão de documentos | Texto da transcrição, campos do modelo e contexto informado | Não, na modalidade paga ou no Vertex AI | Conforme os termos pagos; retenção zero no Vertex AI sob contrato | Global, EUA ou Brasil (Vertex AI, `southamerica-east1`) | DPA do Google Cloud, ISO 27001, SOC 2 |
| AssemblyAI — reserva | Transcrição | Só o áudio extraído | Não | Exclusão após o resultado | EUA ou UE | DPA, SOC 2 Tipo 2 |
| Google Cloud Speech-to-Text v2 — reserva | Transcrição com dados no Brasil | Só o áudio extraído | Não | Transitória | Brasil (`southamerica-east1`) | Contrato do Google Cloud, sem transferência internacional |
| OpenAI (`gpt-4o-mini`) — reserva | Geração | Texto e campos do modelo | Não, na API comercial | Até 30 dias para monitorar abuso, ou zero sob contrato | EUA ou UE | DPA, SOC 2 Tipo 2 |
| Cloudflare | DNS, TLS e túnel | Tráfego HTTPS (metadados e IP de origem) | Não se aplica | Não guarda mídias, transcrições ou documentos | Rede global, com pontos no Brasil | DPA, ISO 27001, SOC 2 |
| Provedor de e-mail | E-mails transacionais | Nome, e-mail, link temporário e título do aviso | Não se aplica | Logs de entrega, em geral de 7 a 30 dias | Conforme o contrato | DPA e TLS obrigatório |
| Servidor próprio do DocFlow | PostgreSQL, Redis, Silo, workers e Loki | Todos os dados persistentes | Não se aplica | Conforme a tabela de retenção | Brasil | Acesso administrativo só pelo Tailscale, RLS e prefixos no Silo |

As reservas ainda não têm adaptador no código: entram só depois de implementadas e
comunicadas às instituições.

> [!IMPORTANT]
> Regras para IA em produção:
>
> 1. O plano gratuito de qualquer provedor de IA é proibido em produção, porque pode
>    permitir o uso dos dados em treino. Só contas pagas, com DPA e exclusão de treino.
> 2. Nada vai a provedor de IA enquanto `ai_processing_enabled` estiver desligado.
> 3. Incluir ou trocar um subprocessador exige aviso às instituições com 30 dias de
>    antecedência.

### Transferência internacional

Quando o provedor processa fora do Brasil (Deepgram nos EUA ou UE, Gemini global):

1. A transferência se apoia no art. 33, II, "b", com as cláusulas-padrão contratuais
   da Resolução CD/ANPD nº 19/2024, DPAs equivalentes e a autorização da controladora
   pelo consentimento de IA.
2. Só o áudio extraído e o texto necessário saem do país, sempre por TLS 1.2 ou
   superior. Os vídeos nunca saem.
3. Para órgãos públicos proibidos de transferir dados para fora do país, as interfaces
   permitem usar o Google Speech-to-Text v2 e o Gemini no Vertex AI, ambos em São
   Paulo — depois de implementado o adaptador de transcrição.

## Direitos dos titulares

Pelos arts. 18 e 19, o titular pode pedir: confirmação do tratamento; acesso; correção
— inclusive do nome de um falante ou de um trecho transcrito —; anonimização, bloqueio
ou eliminação de dados desnecessários; portabilidade; eliminação dos dados tratados
com consentimento, salvo as exceções do art. 16; informação sobre compartilhamentos;
informação sobre a recusa de consentimento; revogação do consentimento; e revisão de
decisões automatizadas (art. 20) — que no DocFlow já é etapa obrigatória.

```mermaid
sequenceDiagram
  autonumber
  participant T as Titular
  participant I as Instituição (ADMIN ou encarregado)
  participant A as API do DocFlow
  participant L as Auditoria

  T->>I: Pede acesso, exportação, correção ou exclusão
  I->>I: Confere a identidade e a base legal (art. 16)
  I->>A: POST /api/v1/lgpd/data-subject-requests
  A->>A: Exporta ou anonimiza, dentro da instituição
  A->>L: Registra o pedido, sem dados pessoais
  A-->>I: Dados em JSON ou comprovante da anonimização
  I-->>T: Resposta simplificada na hora ou completa em até 15 dias
```

- O endpoint atende titulares que são **usuários** da instituição. Pedidos sobre
  participantes de reuniões ou terceiros citados são atendidos pela instituição com as
  ferramentas de edição e exclusão de mídias, transcrições e documentos.
- Se o titular procurar o DocFlow sobre dados de uma instituição cliente, o pedido é
  encaminhado ao encarregado dela em até 2 dias úteis.
- Prazos (art. 19): confirmação simplificada imediata; resposta completa em até 15
  dias corridos do pedido validado.

## Medidas de segurança

- **Isolamento:** `institution_id` em todas as tabelas de negócio, RLS forçada no
  PostgreSQL e prefixo da instituição no Silo. Acesso a outra instituição responde
  `404`, sem revelar que o recurso existe.
- **Criptografia em trânsito:** todo tráfego externo usa HTTPS pela Cloudflare, por um
  túnel de saída, sem portas abertas no roteador.
- **Autenticação e acesso:** senhas guardadas como hash `scrypt` com sal; token de
  acesso de 15 minutos e refresh token trocado a cada uso; limite de tentativas no
  login; perfis `ADMIN` e `EMPLOYEE`; mídias visíveis só ao autor, aos
  administradores e aos compartilhados.
- **Acesso temporário a arquivos:** buckets privados; envios e downloads só por URLs
  assinadas de 15 minutos, emitidas depois de conferir instituição e permissão.
- **Segredos e servidor:** nenhum segredo no Git (verificado no CI por Gitleaks e
  TruffleHog); segredos no Infisical; acesso administrativo só pelo Tailscale, com
  chave SSH.
- **Auditoria:** `audit_logs` só aceita inserção, garantido por triggers no banco.

## Incidentes de segurança

Diante de um incidente que possa causar risco ou dano relevante aos titulares (art.
48 e Resolução CD/ANPD nº 15/2024):

1. **Contenção e investigação:** isolar o componente, revogar credenciais no
   Infisical, preservar logs e auditoria e levantar quais instituições, dados e
   titulares foram afetados.
2. **Aviso às instituições:** em até 24 horas da confirmação, com a descrição, os dados
   possivelmente afetados e as medidas tomadas.
3. **Comunicação à ANPD e aos titulares:** em até 3 dias úteis da ciência pela
   controladora (ou pelo DocFlow, quando controlador), com complemento em até 20 dias
   úteis se a investigação continuar. Todo incidente é registrado internamente por pelo
   menos 5 anos, mesmo sem comunicação.

## Pendências

- [x] Rotina de retenção, trava do consentimento de IA antes de qualquer chamada ao
  provedor e endpoint de pedidos de titulares.
- [x] Agendamento das rotinas no código (`CELERY_BEAT_SCHEDULE`).
- [ ] Contêiner do Celery Beat em produção, para as rotinas rodarem de fato.
- [ ] Backup diário automatizado e criptografado do banco.
- [ ] Preencher os campos entre colchetes da Política de Privacidade e dos Termos de
  Uso, assinar os DPAs com os provedores em uso e designar o encarregado.

## Referências

- Requisitos: RF-30, RF-31, RNF-05, RNF-07, RN-01, RN-06 a RN-08, RN-11, RN-13 a RN-15,
  RN-17
- Issues: DOC-06, DOC-08, DOC-09, DOC-12, BE-05, BE-07, BE-21, BE-24, WK-04, WK-11,
  FE-16, INF-05, INF-08, INF-10
