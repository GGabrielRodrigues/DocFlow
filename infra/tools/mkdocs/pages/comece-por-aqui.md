# Comece por aqui

Escolha a trilha mais próxima do que você vai fazer. Cada uma é uma lista curta, na
ordem em que vale a pena ler.

=== "Entender o produto"

    1. [O que é o DocFlow](visao-geral.md) — o problema, para quem é e como funciona.
    2. [Documento de requisitos](docs/docflow_requisitos.md) — funcionalidades, regras de
       negócio e requisitos não funcionais.
    3. [Catálogo de modelos de documentos](docs/modelos-documentos/README.md) — os
       modelos de ata, ofício e prestação de contas que a IA preenche.
    4. [Governança de dados e LGPD](docs/lgpd-governanca-dados.md) — como os dados
       pessoais são tratados.

=== "Desenvolver"

    1. [Ambiente local](docs/guia-desenvolvimento-local.md) — setup em um comando, API,
       workers e frontend.
    2. [Como contribuir](CONTRIBUTING.md) — branches, commits e pull requests.
    3. [Visão da arquitetura](arquitetura.md) — os componentes e o caminho de uma
       gravação até o documento.
    4. [Contrato da API](contracts/docs/contrato-api.md) — a fronteira entre backend e
       frontend.

    Depois, siga para o módulo em que vai trabalhar:

    - **Backend:** [Backend](apps/server/README.md),
      [Modelo de domínio](apps/server/docs/modelo-dominio.md) e
      [Multi-tenancy](apps/server/docs/multi-tenancy.md).
    - **Frontend:** [Arquitetura do frontend](apps/web/docs/arquitetura-frontend.md).
    - **IA:** [Provedores de IA](apps/server/docs/provedores-ia.md) e
      [Avaliação da IA](docs/modelos-documentos/evals/README.md).

=== "Operar em produção"

    1. [Runbook de produção](docs/runbook-operacao.md) — deploy, rollback, segredos,
       backup e incidentes.
    2. [Infraestrutura](infra/README.md) — como o Terraform está organizado.
    3. [Catálogo de módulos](infra/docs/catalogo-modulos.md) — cada serviço, sua rede e
       como é exposto.
    4. [Variáveis e segredos](infra/docs/variaveis-e-segredos.md) — o que fica no
       Infisical e onde é usado.
    5. [Servidor](infra/docs/servidor.md) — a máquina on-premise.

## Convenções desta documentação

- **Perfis** são escritos como no sistema: *Administrador* e *Funcionário*.
- **Status de documento** aparecem como na interface: *Rascunho*, *Em validação*,
  *Aprovado* e *Devolvido*. No código e na API, os mesmos status são `DRAFT`,
  `IN_VALIDATION`, `APPROVED` e `RETURNED`.
- Links para código-fonte e arquivos de configuração abrem o arquivo no GitHub.
