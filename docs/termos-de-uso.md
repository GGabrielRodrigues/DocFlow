# Termos de Uso — DocFlow *(Rascunho v0.1)*

> [!WARNING]
> **Documento em versão rascunho (`DOC-12`).** Esta minuta estabelece as condições técnicas, operacionais e de governança de uso do **DocFlow** alinhadas aos requisitos do produto e à LGPD. Antes da contratação comercial ou publicação em produção, os campos entre colchetes (`[...]`) devem ser preenchidos e o instrumento deve passar por revisão jurídica formal (incluindo adequação para contratações públicas sob a Lei nº 14.133/2021, quando aplicável).

**Última atualização:** `[DD/MM/AAAA]`  
**Versão:** `0.1 (Rascunho)`

---

## 1. Aceitação e Partes

Estes Termos de Uso (**"Termos"**) regulam o acesso e a utilização da plataforma SaaS **DocFlow**, disponibilizada por **`[RAZÃO SOCIAL DA OPERADORA DO DOCFLOW]`**, inscrita no CNPJ sob o nº **`[00.000.000/0001-00]`**, com sede em **`[ENDEREÇO COMPLETO]`** (**"DocFlow"**), pela pessoa jurídica contratante (**"Instituição Cliente"** — incluindo órgãos públicos, secretarias, escolas, ONGs ou empresas) e por seus usuários autorizados (**"Usuários"**).

Ao cadastrar uma instituição, aceitar convite de acesso ou utilizar a plataforma, a Instituição Cliente e seus Usuários declaram ter lido, compreendido e aceitado integralmente estes Termos e a [Política de Privacidade](./politica-de-privacidade.md). Caso o cadastro seja realizado em nome de uma instituição, o declarante assegura possuir poderes para vinculá-la.

---

## 2. Objeto da Plataforma

O DocFlow é uma plataforma em modelo **Software como Serviço (SaaS) multi-instituição** que oferece ferramentas para:
1. Gestão de conta institucional, usuários e perfis de acesso (`Administrador` e `Funcionário`);
2. Envio (upload multipart retomável), armazenamento privado e compressão de arquivos de vídeo e áudio de reuniões;
3. Transcrição em língua portuguesa do Brasil (`pt-BR`) com separação de falantes (diarização neutra) e editor sincronizado com o player;
4. Biblioteca de modelos padronizados de documentos (como atas, ofícios, memorandos e prestações de contas);
5. Geração assistida por Inteligência Artificial e revisão automatizada de documentos a partir das transcrições, com vínculo de evidências e sinalização de campos pendentes;
6. Fluxo de validação humana (`Rascunho` → `Em validação` → `Aprovado` / `Devolvido`), controle de versões, exportação (`DOCX`, `PDF`, `TXT`, `SRT`, `VTT`) e trilha de auditoria imutável.

---

## 3. Cadastro, Contas e Perfis de Acesso

### 3.1. Cadastro Institucional
- A Instituição Cliente é responsável pela veracidade e atualização dos dados cadastrais informados (nome, tipo, CNPJ, contato e endereço) e pela designação de ao menos **1 (um) Administrador ativo** durante toda a vigência da conta.
- Por medida de continuidade administrativa, o sistema impede a inativação ou remoção do último Administrador ativo da instituição.

### 3.2. Perfis e Credenciais
- **`Administrador`:** gerencia usuários, perfis, modelos institucionais, configurações de retenção de dados, habilitação de provedores de IA em nuvem, cotas e consulta à trilha de auditoria.
- **`Funcionário`:** realiza envio e compressão de mídias, solicita transcrições, edita transcrições e documentos, e valida (aprova ou devolve com justificativa) os documentos cuja geração solicitou.
- As credenciais de acesso (e-mail e senha) são pessoais e intransferíveis. O Usuário deve manter sigilo sobre sua senha e comunicar imediatamente ao Administrador da Instituição e à DocFlow em caso de suspeita de acesso indevido.
- A inativação de um Usuário bloqueia imediatamente novas autenticações, preservando os registros históricos e a autoria dos atos já praticados na plataforma.

---

## 4. Limites Técnicos, Cotas e Uso Aceitável

### 4.1. Limites Técnicos da Versão Atual (MVP)
- **Tamanho máximo por arquivo de mídia:** até **10 GB**;
- **Duração máxima por gravação:** até **2h30 (150 minutos)**;
- **Idioma suportado na interface e na transcrição:** **Português do Brasil (`pt-BR`)**;
- **Formatos aceitos:** vídeo (`MP4`, `MKV`, `MOV`, `WebM`) e áudio (`MP3`, `WAV`, `M4A`, `FLAC`, `OGG`). Arquivos corrompidos, sem faixa de áudio ou acima dos limites serão recusados antes do processamento.

### 4.2. Cotas de Consumo
- O uso de **minutos de transcrição**, **tokens de IA** e **capacidade de armazenamento** está sujeito às cotas do plano contratado pela Instituição Cliente. Ao atingir o limite da cota, novos processamentos sujeitos a cota poderão ser temporariamente suspensos até renovação do ciclo ou ajuste do plano, com aviso ao Administrador.
- A funcionalidade de **compressão de vídeo** é disponibilizada de forma ilimitada no escopo do MVP, respeitando a fila de processamento da infraestrutura e o uso de boa-fé, sem sobrescrever o arquivo original.

### 4.3. Condutas Proibidas
É vedado à Instituição Cliente e aos Usuários:
1. Enviar gravações obtidas de forma ilícita, clandestina ou em violação à privacidade, à honra ou aos direitos de imagem e voz dos participantes;
2. Utilizar a plataforma para armazenar ou disseminar conteúdo ilegal, discriminatório, difamatório, malicioso (*malware*) ou que viole direitos de terceiros;
3. Tentar contornar mecanismos de isolamento multi-tenant, autenticação, *rate limiting* ou controles de cota, bem como realizar engenharia reversa ou testes de intrusão não autorizados;
4. Compartilhar credenciais de acesso entre múltiplos indivíduos ou revender o acesso à plataforma sem autorização expressa por escrito da DocFlow;
5. Inserir instruções maliciosas (*prompt injection*) com o objetivo de comprometer o funcionamento dos serviços de IA ou extrair configurações internas da plataforma.

---

## 5. Uso Responsável de Inteligência Artificial e Validação Humana Obrigatória

O DocFlow utiliza modelos de Inteligência Artificial em nuvem (mediante habilitação expressa do Administrador da Instituição) exclusivamente como **ferramenta de apoio produtivo**. A Instituição Cliente reconhece e concorda que:

1. **A IA não emite documentos oficiais:** todo documento gerado automaticamente inicia no estado **Rascunho** e não produz efeito administrativo, jurídico ou institucional sem **revisão e aprovação expressa por um humano responsável**.
2. **Dever de conferência:** embora o DocFlow aplique salvaguardas técnicas para vincular evidências da transcrição e marcar campos ausentes como **Pendentes** (bloqueando a aprovação enquanto houver pendências obrigatórias), modelos de transcrição e linguagem podem apresentar imprecisões em áudio com ruído, sotaques, siglas ou sobreposição de vozes. A verificação integral do texto, nomes, valores, prazos e deliberações antes da aprovação e exportação é de **responsabilidade exclusiva da Instituição Cliente e do Usuário validador**.
3. **Diarização sem biometria:** a separação de falantes usa rótulos genéricos (`Falante 1`, `Falante 2`, ...). A correta atribuição de nomes reais aos falantes depende de conferência e edição humana.

---

## 6. Obrigações da Instituição Cliente Quanto à Privacidade e LGPD

Na qualidade de **Controladora** dos dados pessoais inseridos na plataforma, a Instituição Cliente obriga-se a:
1. Assegurar **base legal válida** sob a LGPD para gravar reuniões, realizar upload de mídias, transcrevê-las e gerar documentos contendo dados pessoais (incluindo eventual menção a dados sensíveis ou de crianças e adolescentes, conforme arts. 7º, 11, 14 e 23 da LGPD);
2. **Informar previamente os participantes** das reuniões sobre a gravação e sobre o uso de transcrição/geração assistida no DocFlow, colhendo consentimento específico sempre que essa for a base legal exigida;
3. Configurar conscientemente a **política de retenção de mídias** (`retention_days`) e a **habilitação de provedores de IA em nuvem** (`ai_cloud_enabled`), observando eventuais normas internas ou setoriais aplicáveis à sua instituição;
4. Gerenciar adequadamente permissões de usuários, revogar prontamente acessos de colaboradores desligados e responder como ponto principal às solicitações dos titulares de dados (Art. 18 da LGPD).

O detalhamento técnico das obrigações de proteção de dados e o inventário de subprocessadores constam na [Política de Privacidade](./politica-de-privacidade.md) e no documento de [Governança de Dados e LGPD](./lgpd-governanca-dados.md), que integram estes Termos como **Anexo de Proteção de Dados (DPA)** para todos os efeitos contratuais.

---

## 7. Propriedade Intelectual

### 7.1. Propriedade da DocFlow
Todos os direitos sobre o software, código-fonte, arquitetura, interfaces, marca **DocFlow**, documentação técnica e modelos padrão do sistema pertencem exclusivamente à DocFlow ou aos seus licenciadores. Estes Termos concedem à Instituição Cliente apenas uma licença limitada, não exclusiva, intransferível e revogável para uso da plataforma durante a vigência da contratação.

### 7.2. Propriedade dos Dados da Instituição Cliente
A Instituição Cliente mantém **100% da titularidade e propriedade intelectual** sobre todos os vídeos, áudios, transcrições, modelos institucionais próprios e documentos criados, enviados ou exportados no DocFlow. A Instituição concede à DocFlow apenas uma licença restrita e temporária para hospedar, processar, transcrever, formatar e exibir esses conteúdos **estritamente para prestar o serviço contratado**.

A DocFlow **não utiliza** conteúdos da Instituição Cliente para treinar modelos próprios ou de terceiros.

---

## 8. Disponibilidade, Suporte e Manutenção

- A DocFlow empenhará esforços comercialmente razoáveis para manter a plataforma disponível com meta de disponibilidade mensal de **`99%`** na fase inicial, excluídas janelas de manutenção programada previamente comunicadas, falhas na conexão de internet do usuário, casos fortuitos, força maior ou indisponibilidade de provedores externos de IA/nuvem fora do controle direto da DocFlow.
- O processamento de vídeos, transcrições e geração de documentos ocorre de forma assíncrona, com acompanhamento de status em tempo real e mecanismos de retentativa/reprocessamento em caso de falhas transitórias.
- Canais de suporte e prazos de atendimento seguem o plano contratado: `[suporte@dominio-a-definir.com.br]`.

---

## 9. Suspensão e Encerramento da Conta

1. **Encerramento pela Instituição Cliente:** o Administrador poderá solicitar o cancelamento da conta a qualquer momento, respeitadas as condições financeiras do plano contratado.
2. **Suspensão ou rescisão pela DocFlow:** a DocFlow poderá suspender temporariamente acessos ou encerrar a conta em caso de violação grave destes Termos (especialmente condutas proibidas da Seção 4.3), inadimplência prolongada após notificação prévia, risco iminente à segurança da infraestrutura ou determinação judicial/legal.
3. **Portabilidade e eliminação após encerramento:** encerrada a conta, a Instituição Cliente terá o prazo de **30 (trinta) dias** para exportar seus documentos e transcrições. Findo esse período, todos os dados da instituição serão eliminados definitivamente em até **15 (quinze) dias úteis**, ressalvados os registros cuja guarda seja imposta por lei (como registros de acesso e obrigações fiscais).

---

## 10. Limitação de Responsabilidade

1. A DocFlow responde pelos danos diretos comprovadamente causados por falha técnica atribuível à sua atuação em desconformidade com estes Termos ou com a LGPD (na condição de Operadora, nos limites do Art. 42 da Lei nº 13.709/2018).
2. A DocFlow **não se responsabiliza** por:
   - Conteúdo, veracidade, legalidade ou consequências administrativas/jurídicas de documentos aprovados e utilizados pela Instituição Cliente sem a devida revisão humana;
   - Ausência de aviso prévio ou de base legal para gravação de reuniões pela Instituição Cliente;
   - Danos indiretos, lucros cessantes ou perda de oportunidade decorrentes de uso inadequado da plataforma ou de indisponibilidade de serviços de terceiros/conectividade local do usuário;
   - Exclusões realizadas intencionalmente por usuários autorizados da própria Instituição ou por regras de retenção configuradas pelo Administrador.
3. Nos limites permitidos pela legislação brasileira, a responsabilidade agregada da DocFlow em contratos privados fica limitada ao valor efetivamente pago pela Instituição Cliente nos **12 (doze) meses** anteriores ao evento danoso *(cláusula sujeita a adequação em contratos com a Administração Pública)*.

---

## 11. Alterações Destes Termos

A DocFlow poderá atualizar estes Termos para refletir evoluções tecnológicas, novos recursos ou exigências legais. Alterações materiais serão comunicadas aos Administradores das Instituições Clientes com antecedência mínima de **30 (trinta) dias** antes de sua entrada em vigor. A continuidade do uso após o prazo implicará concordância com a versão atualizada; em caso de discordância, a Instituição poderá encerrar a conta sem penalidade e exercer a exportação de seus dados.

---

## 12. Disposições Gerais e Foro

- Caso qualquer cláusula destes Termos seja considerada inválida ou inexequível, as demais permanecerão em pleno vigor.
- Estes Termos são regidos pelas leis da **República Federativa do Brasil**.
- Fica eleito o foro da Comarca de **`[CIDADE/UF A DEFINIR]`** para dirimir quaisquer controvérsias oriundas destes Termos, com renúncia a qualquer outro, por mais privilegiado que seja *(ressalvado o foro competente obrigatório em contratações com entes da Administração Pública)*.
