# Política de Privacidade — DocFlow *(Rascunho v0.1)*

> [!WARNING]
> **Documento em versão rascunho (`DOC-12`).** Este texto serve como minuta operacional e técnica alinhada à arquitetura real do DocFlow e à LGPD (Lei nº 13.709/2018). Antes da disponibilização pública em produção, os campos marcados entre colchetes (`[...]`) devem ser preenchidos e a versão final deve passar por revisão jurídica formal.

**Última atualização:** `[DD/MM/AAAA]`  
**Versão:** `0.1 (Rascunho)`

---

## 1. Sobre Esta Política

Esta Política de Privacidade explica de forma clara como a **`[RAZÃO SOCIAL DA OPERADORA DO DOCFLOW]`**, inscrita no CNPJ sob o nº **`[00.000.000/0001-00]`**, com sede em **`[ENDEREÇO COMPLETO]`** (doravante **"DocFlow"**), trata dados pessoais no contexto da plataforma SaaS multi-instituição **DocFlow** — destinada à gestão de gravações de reuniões, transcrição em português com separação de falantes, geração assistida de documentos administrativos (como atas, ofícios, memorandos e prestações de contas), validação humana e trilha de auditoria.

O tratamento de dados pessoais realizado no DocFlow observa rigorosamente a **Lei Geral de Proteção de Dados Pessoais (Lei nº 13.709/2018 — LGPD)**, o **Marco Civil da Internet (Lei nº 12.965/2014)** e as resoluções vigentes da **Autoridade Nacional de Proteção de Dados (ANPD)**.

---

## 2. Quem é Controlador e Quem é Operador?

O DocFlow é uma plataforma **B2B / B2G (multi-instituição)** utilizada por escolas, secretarias, órgãos públicos, ONGs e organizações privadas (**"Instituição Cliente"**):

1. **Instituição Cliente como Controladora:** em relação às gravações de reuniões, transcrições, nomes de falantes, documentos administrativos e contas de seus servidores ou colaboradores, a **Instituição Cliente** é a **Controladora** dos dados pessoais. Cabe a ela definir a finalidade e a base legal das gravações, avisar previamente os participantes, configurar o prazo de retenção e habilitar o uso de provedores de IA em nuvem.
2. **DocFlow como Operadora:** em relação aos dados inseridos pela Instituição Cliente, a **DocFlow** atua como **Operadora**, tratando os dados exclusivamente conforme as instruções contratuais, as configurações da conta da Instituição e esta Política.
3. **DocFlow como Controladora Independente:** a DocFlow atua como Controladora apenas quanto aos dados necessários para gestão comercial/contratual da conta institucional, suporte técnico, segurança da plataforma, prevenção contra fraudes e cumprimento de obrigações legais próprias (como a guarda de registros de acesso à aplicação).

---

## 3. Quais Dados Pessoais Tratamos

De acordo com o uso da plataforma pela Instituição Cliente, podem ser tratados os seguintes dados:

### 3.1. Dados de Conta e Acesso
- Nome completo, endereço de e-mail institucional, perfil de acesso (`Administrador` ou `Funcionário`), status da conta (`Ativo` ou `Inativo`) e data/hora do último login;
- Senha armazenada **exclusivamente em formato cifrado (hash forte `Argon2id`)**, jamais em texto legível;
- Dados cadastrais da instituição (nome, tipo, CNPJ, e-mail, telefone e endereço de contato).

### 3.2. Mídias de Reuniões (Vídeo e Áudio)
- Arquivos de vídeo (`MP4`, `MKV`, `MOV`, `WebM`) e áudio (`MP3`, `WAV`, `M4A`, `FLAC`, `OGG`) enviados por usuários autorizados, respeitando os limites técnicos de até **10 GB** e **2h30 de duração**;
- Imagem e voz dos participantes captadas na gravação, bem como telas eventualmente compartilhadas.
- **Importante:** o DocFlow **não realiza reconhecimento facial nem reconhecimento biométrico de voz**. Os falantes são separados automaticamente com rótulos neutros (`Falante 1`, `Falante 2`, ...) e só recebem nomes reais quando um usuário humano os renomeia manualmente.

### 3.3. Transcrições e Documentos Administrativos
- Texto transcrito em português (`pt-BR`) com marcações de tempo (*timestamps*), identificação de falantes e histórico de revisões humanas;
- Conteúdo de documentos administrativos gerados ou editados (atas, ofícios, memorandos, prestações de contas), evidências vinculadas à transcrição, justificativas de devolução, versões anteriores e arquivos exportados (`.docx`, `.pdf`, `.txt`, `.srt`, `.vtt`).
- **Dados sensíveis e de menores:** o DocFlow não solicita dados pessoais sensíveis nem dados de crianças ou adolescentes para funcionar. Caso tais informações sejam mencionadas oralmente em uma reunião (por exemplo, em conselhos escolares ou reuniões de assistência social), a Instituição Controladora é responsável por assegurar a base legal específica (arts. 11 e 14 da LGPD) e aplicar minimização e prazos curtos de retenção.

### 3.4. Dados Técnicos, Segurança e Auditoria
- Endereço IP, identificadores de sessão, `X-Request-ID`, registros imutáveis de auditoria (quem realizou login, upload, geração, edição, aprovação, devolução, exportação ou exclusão, e quando) e métricas de consumo de cotas da instituição (minutos transcritos, espaço utilizado e tokens de IA).

---

## 4. Para Quais Finalidades e com Quais Bases Legais Tratamos os Dados

Tratamos dados pessoais apenas para finalidades legítimas, específicas e informadas:

| Finalidade | Principais Bases Legais (LGPD) |
| :--- | :--- |
| Autenticação, controle de acesso por perfil e isolamento entre instituições | Execução de contrato (Art. 7º, V) e, para órgãos públicos, execução de políticas públicas/competências legais (Art. 7º, III e Art. 23) |
| Armazenamento privado, pré-visualização e compressão de gravações de reuniões | Execução de contrato (Art. 7º, V), cumprimento de obrigação legal (Art. 7º, II), execução de políticas públicas (Art. 7º, III) ou legítimo interesse/consentimento definidos pela Instituição Controladora |
| Transcrição de áudio com separação de falantes e geração/revisão assistida de documentos por IA | Execução das funcionalidades contratadas sob instrução e habilitação expressa da Instituição Controladora (`ai_cloud_enabled`), vinculada à base legal da reunião |
| Envio de e-mails transacionais (convite de usuário, redefinição de senha, aviso de documento para validação e conclusão de processamento) | Execução de contrato (Art. 7º, V) |
| Trilha de auditoria imutável, segurança da informação, prevenção contra ataques/força bruta e guarda de registros de acesso | Cumprimento de obrigação legal (Art. 7º, II — incluindo Art. 15 do Marco Civil da Internet) e legítimo interesse para proteção da plataforma e dos usuários (Art. 7º, IX) |
| Atendimento a solicitações de titulares e cumprimento de ordens legais ou regulatórias | Cumprimento de obrigação legal ou regulatória (Art. 7º, II) e exercício regular de direitos (Art. 7º, VI) |

---

## 5. Uso de Inteligência Artificial e Revisão Humana Obrigatória

A transparência no uso de Inteligência Artificial é um compromisso central do DocFlow:

1. **Habilitação explícita pela Instituição:** nenhum áudio ou texto é enviado a provedores de IA em nuvem sem que o Administrador da Instituição tenha habilitado expressamente essa integração nas configurações da conta.
2. **Minimização de dados enviados à IA:** vídeos completos **nunca** são enviados a provedores externos de IA. O DocFlow extrai localmente apenas o áudio normalizado para transcrição e descarta o arquivo temporário logo após o processamento.
3. **Proibição de uso para treinamento de IA:** o DocFlow contrata exclusivamente planos comerciais de API com compromisso contratual (DPA) de **não utilização dos dados de clientes para treinamento de modelos de IA**.
4. **Sem decisões exclusivamente automatizadas (Art. 20 da LGPD):** a IA do DocFlow atua apenas como assistente de redação. Todo documento gerado nasce como **Rascunho**, destaca campos não encontrados como **Pendentes** (sem jamais inventar informações), vincula cada dado extraído ao trecho original da transcrição e **exige revisão e aprovação humana** para se tornar oficial.

---

## 6. Compartilhamento de Dados e Transferência Internacional

A DocFlow **não vende, aluga nem compartilha** dados pessoais para fins publicitários ou de marketing. O compartilhamento ocorre estritamente com:

1. **Usuários autorizados da mesma Instituição:** conforme os perfis (`Administrador` e `Funcionário`) e compartilhamentos explícitos de mídia configurados pela própria Instituição. Instituições diferentes jamais têm acesso aos dados umas das outras.
2. **Subprocessadores essenciais à operação:**
   - **Provedor de Transcrição em Nuvem** (padrão atual: **Deepgram Nova-3**; alternativas configuráveis: **AssemblyAI** ou **Google Cloud Speech-to-Text V2** em São Paulo/Brasil) — recebe somente o áudio extraído quando a transcrição em nuvem está habilitada;
   - **Provedor de Modelo de Linguagem — LLM** (padrão atual: **Google Gemini 2.5 Flash** em modalidade comercial paga; alternativa configurável: **OpenAI**) — recebe somente o texto da transcrição e a estrutura do modelo quando a geração/revisão por IA está habilitada;
   - **Infraestrutura de borda e segurança** (**Cloudflare**) — provê DNS, proteção contra ataques e criptografia TLS em trânsito, sem armazenar persistentemente mídias ou documentos;
   - **Serviço de envio de e-mails transacionais (SMTP)** — recebe apenas nome, e-mail e metadados de notificação (nunca vídeos, áudios ou transcrições).
3. **Autoridades públicas ou judiciais:** exclusivamente quando houver determinação legal, regulatória ou ordem judicial válida.

### Transferência Internacional de Dados
Os servidores principais do DocFlow (banco de dados, armazenamento de vídeos e documentos) operam no **Brasil**. Quando a Instituição habilita provedores de IA cuja infraestrutura está localizada no exterior (como Estados Unidos ou União Europeia), a transferência internacional observa o **Art. 33 da LGPD** e a **Resolução CD/ANPD nº 19/2024**, respaldada por Acordos de Processamento de Dados (DPA), Cláusulas-Padrão Contratuais (CPCs), criptografia em trânsito e minimização de dados. Para órgãos públicos ou instituições que exijam residência estrita em território nacional, o DocFlow oferece opção de contratação utilizando provedores configurados exclusivamente na região **São Paulo (`southamerica-east1`)**.

A lista atualizada de subprocessadores está documentada em [`docs/lgpd-governanca-dados.md`](./lgpd-governanca-dados.md). Alterações relevantes de subprocessadores serão notificadas às Instituições Controladoras com antecedência mínima de **30 (trinta) dias**.

---

## 7. Por Quanto Tempo Armazenamos os Dados (Retenção e Descarte)

Mantemos os dados pessoais apenas pelo tempo necessário para cumprir as finalidades descritas ou obrigações legais:

- **Uploads incompletos ou cancelados:** descartados automaticamente em até **24 horas**.
- **Arquivos temporários de processamento (extração de áudio/conversão):** apagados imediatamente após a conclusão ou cancelamento da tarefa.
- **Vídeos, áudios e transcrições:** seguem o prazo de retenção configurado pelo Administrador da Instituição (padrão sugerido de **90 dias**) ou são excluídos imediatamente sob demanda pelo usuário autorizado.
- **Documentos aprovados:** permanecem disponíveis sob responsabilidade da Instituição Cliente mesmo após a exclusão da mídia original, para preservar o histórico administrativo e obrigações legais de guarda documental.
- **Trilha de auditoria:** mantida de forma imutável pelo prazo legal mínimo de **6 meses** (Marco Civil da Internet) e até **5 anos** para governança e prestação de contas.
- **Logs técnicos operacionais e backups:** submetidos a rotação periódica (padrão de **30 dias**).
- **Encerramento da conta institucional:** disponibilizamos janela de **30 dias** para exportação dos dados pela Instituição; após esse prazo, os dados do tenant são eliminados de forma definitiva em até **15 dias úteis**, ressalvadas as hipóteses legais de guarda obrigatória (Art. 16 da LGPD).

---

## 8. Como Protegemos os Dados (Segurança da Informação)

Adotamos medidas técnicas e administrativas rigorosas de proteção, incluindo:
- Isolamento lógico estrito entre instituições no banco de dados (**Row-Level Security — RLS** no PostgreSQL) e no armazenamento de arquivos (prefixos isolados por instituição);
- Criptografia em trânsito (**HTTPS/TLS**) em todas as comunicações entre navegador, API, armazenamento e provedores externos;
- Armazenamento de senhas com algoritmo resistente a força bruta (**Argon2id**), sessões com tokens de curta duração e proteção contra tentativas excessivas de login;
- Acesso a arquivos de vídeo, áudio e documentos exclusivamente por meio de **URLs pré-assinadas temporárias** com expiração curta;
- Segregação de credenciais em cofre seguro (**Infisical**), acesso administrativo ao servidor restrito a rede privada (**VPN Tailscale**) e trilha de auditoria imutável (*append-only*).

Em caso de incidente de segurança com risco ou dano relevante aos titulares, seguiremos o plano de resposta a incidentes da DocFlow, comunicando a Instituição Controladora em até **24 horas** após a confirmação e observando o prazo da **Resolução CD/ANPD nº 15/2024** (**3 dias úteis**) para comunicação à ANPD e aos titulares.

---

## 9. Cookies e Armazenamento Local no Navegador

O DocFlow utiliza **apenas recursos estritamente necessários** ao funcionamento seguro da aplicação (como controle de sessão autenticada, proteção contra CSRF/abuso e retomada temporária de uploads de arquivos grandes em andamento). **Não utilizamos cookies de publicidade, rastreamento entre sites ou perfilamento comportamental.**

---

## 10. Seus Direitos como Titular de Dados (Art. 18 da LGPD)

Você pode exercer, a qualquer momento, os seguintes direitos previstos na LGPD:
- **Confirmação e acesso** aos seus dados pessoais;
- **Correção** de dados incompletos, inexatos ou desatualizados;
- **Anonimização, bloqueio ou eliminação** de dados desnecessários, excessivos ou tratados em desconformidade com a lei;
- **Portabilidade** dos dados, na forma da regulamentação da ANPD;
- **Eliminação** de dados tratados com base no seu consentimento (ressalvadas as hipóteses legais de guarda);
- **Informação** sobre o compartilhamento de dados com terceiros e sobre a possibilidade e consequências de não fornecer consentimento;
- **Revogação do consentimento**, quando aplicável;
- **Petição** perante a ANPD e órgãos de defesa do consumidor.

### Como exercer seus direitos
- **Se os seus dados constam em reuniões, transcrições ou documentos de uma escola, órgão público, ONG ou empresa cliente do DocFlow:** entre em contato diretamente com o **Administrador ou Encarregado (DPO) da respectiva Instituição Controladora**, que possui ferramentas dedicadas na plataforma para exportar, corrigir ou excluir os seus dados.
- **Se você entrou em contato com a DocFlow diretamente ou trata-se de dados sob controle próprio da DocFlow:** envie sua solicitação ao nosso Encarregado pelo Tratamento de Dados Pessoais (DPO) pelo canal abaixo. Solicitações referentes a dados controlados por uma Instituição Cliente serão encaminhadas à respectiva Controladora em até **2 dias úteis**.

Responderemos às solicitações validadas de forma imediata (em formato simplificado) ou em até **15 (quinze) dias corridos** (declaração completa, conforme Art. 19 da LGPD).

---

## 11. Canal do Encarregado pelo Tratamento de Dados Pessoais (DPO)

Para dúvidas sobre esta Política, exercício de direitos ou comunicação de incidentes, contate nosso Encarregado (DPO):

- **Encarregado (DPO):** `[NOME DO ENCARREGADO / RESPONSÁVEL]`
- **E-mail:** `[dpo@dominio-a-definir.com.br]`
- **Endereço postal:** `[ENDEREÇO COMPLETO DA SEDE]`

---

## 12. Alterações Desta Política

Esta Política poderá ser atualizada para refletir melhorias na plataforma, novos requisitos legais ou ajustes regulatórios da ANPD. Alterações materiais serão comunicadas previamente aos Administradores das Instituições Clientes por e-mail ou aviso na interface do DocFlow, com indicação destacada da nova data de vigência.
