# O que é o DocFlow

Secretarias, escolas e ONGs produzem todos os dias documentos que nascem de uma
reunião: a **ata** do conselho, o **ofício** combinado com outra secretaria, a
**prestação de contas** apresentada à diretoria. Escrever esses documentos à mão a
partir de anotações ou de uma gravação toma horas, e o resultado varia de pessoa para
pessoa.

O DocFlow parte da própria gravação. Ele transcreve a reunião, identifica quem falou,
preenche o modelo de documento da instituição com o que foi dito — apontando o trecho
da gravação que sustenta cada informação — e deixa a decisão final com uma pessoa.

## Para quem é

O foco inicial são **órgãos públicos e secretarias, instituições de ensino e ONGs**.
Dentro de cada instituição, o sistema tem dois perfis:

| Quem | O que busca | Perfil no DocFlow |
| :--- | :--- | :--- |
| Servidor ou assistente administrativo | Gerar e revisar documentos em menos tempo | Funcionário |
| Coordenador ou chefe de área | Padronizar os documentos da área e validá-los | Funcionário ou Administrador |
| Diretor ou gestor | Gerenciar a equipe e acompanhar a produção | Administrador |
| Responsável de TI | Segurança, LGPD e auditoria da instituição | Administrador |

## Como funciona

1. **Envio da gravação.** Vídeo ou áudio de até 2h30 e 10 GB, enviado em partes direto
   para o armazenamento — o envio pode ser retomado se a conexão cair.
2. **Transcrição.** A fala é transcrita em português com separação de falantes, que
   podem ser renomeados e corrigidos num editor sincronizado com o vídeo.
3. **Geração do documento.** A partir da transcrição e de um modelo (ata, ofício,
   prestação de contas), a IA extrai cada campo do documento junto com a evidência na
   transcrição.
4. **Revisão.** Campos sem evidência ficam **pendentes** e campos com informação
   conflitante ficam **ambíguos**, para a pessoa completar ou confirmar. O editor
   guarda cada alteração como uma nova versão.
5. **Validação.** O próprio solicitante envia o documento para validação e o aprova ou
   devolve com justificativa. Campos obrigatórios pendentes impedem a aprovação.
6. **Exportação.** O documento aprovado é exportado em DOCX ou PDF no formato do modelo
   da instituição.

```mermaid
stateDiagram-v2
  direction LR
  [*] --> Rascunho
  Rascunho --> EmValidacao : enviar
  EmValidacao --> Aprovado : aprovar
  EmValidacao --> Devolvido : devolver
  Devolvido --> Rascunho : editar
  Devolvido --> EmValidacao : reenviar
  Aprovado --> Rascunho : nova versão
  EmValidacao : Em validação
```

## Princípios do produto

!!! info "A IA nunca inventa"
    Todo valor preenchido pela IA aponta para o trecho da transcrição de onde saiu. Sem
    evidência, o campo fica pendente — nunca é completado por suposição.

**Revisão humana sempre.** A IA prepara o rascunho; nenhum documento é aprovado sem
que uma pessoa o valide.

**Cada instituição isolada.** O DocFlow é multi-instituição: dados, mídias e documentos
de uma instituição nunca são visíveis para outra, inclusive no banco de dados.

**Tudo rastreável.** Cada edição gera uma versão, versões podem ser comparadas e
restauradas, e as ações relevantes ficam numa trilha de auditoria.

**Dados pessoais com cuidado.** O processamento por IA depende de consentimento da
instituição, e mídias e transcrições seguem políticas de retenção. Os detalhes estão em
[Governança de dados e LGPD](docs/lgpd-governanca-dados.md).

## O que está no escopo

| No MVP | Depois do MVP |
| :--- | :--- |
| Instituições, usuários e os perfis Administrador e Funcionário | Outros idiomas além do português |
| Envio de vídeo e áudio com retomada e compressão | Modelos de IA executados localmente |
| Transcrição em português com falantes | Vários documentos a partir de uma reunião |
| Biblioteca de modelos por instituição | Modelos próprios com detecção automática de campos |
| Geração assistida com detecção de campos ausentes | Geração em lote e busca semântica |
| Revisão, validação e histórico de versões | Assinatura digital e integração com o SEI |
| Exportação DOCX e PDF e trilha de auditoria | Login único (SSO) |

Os requisitos completos, com regras de negócio e requisitos não funcionais, estão no
[Documento de requisitos](docs/docflow_requisitos.md).
