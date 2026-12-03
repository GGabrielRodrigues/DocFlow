---
hide:
  - navigation
  - toc
---

# Documentação do DocFlow

O **DocFlow** transforma reuniões gravadas em documentos institucionais prontos para
assinatura. A gravação vira transcrição com identificação de quem falou; a IA preenche
atas, ofícios e prestações de contas a partir do que foi dito; e uma pessoa revisa,
valida e exporta o resultado em DOCX ou PDF.

```mermaid
flowchart LR
  A["Gravação<br/>vídeo ou áudio"] --> B["Transcrição<br/>com falantes"]
  B --> C["Documento gerado<br/>pela IA"]
  C --> D["Revisão<br/>humana"]
  D --> E["Validação"]
  E --> F["Exportação<br/>DOCX · PDF"]
```

## Por onde começar

<div class="grid cards" markdown>

-   :material-compass-outline:{ .lg .middle } **Comece por aqui**

    ---

    Trilhas de leitura para quem chega agora: produto, desenvolvimento ou operação.

    [:octicons-arrow-right-24: Escolher uma trilha](comece-por-aqui.md)

-   :material-lightbulb-on-outline:{ .lg .middle } **O que é o DocFlow**

    ---

    O problema, para quem é, como funciona e os princípios que guiam o produto.

    [:octicons-arrow-right-24: Visão geral](visao-geral.md)

-   :material-laptop:{ .lg .middle } **Rodar localmente**

    ---

    Setup em um comando, serviços de apoio, API, workers e frontend.

    [:octicons-arrow-right-24: Ambiente local](docs/guia-desenvolvimento-local.md)

-   :material-sitemap-outline:{ .lg .middle } **Arquitetura**

    ---

    Os componentes, como uma gravação vira documento e as decisões por trás disso.

    [:octicons-arrow-right-24: Visão da arquitetura](arquitetura.md)

-   :material-api:{ .lg .middle } **Contrato da API**

    ---

    Autenticação, erros, paginação e o catálogo de endpoints da `/api/v1`.

    [:octicons-arrow-right-24: Contrato da API](contracts/docs/contrato-api.md)

-   :material-server-outline:{ .lg .middle } **Operação**

    ---

    Deploy, rollback, rotação de segredos, backup e resposta a incidentes.

    [:octicons-arrow-right-24: Runbook de produção](docs/runbook-operacao.md)

</div>

## O repositório em uma olhada

| Onde | O que tem |
| :--- | :--- |
| `apps/web` | Interface web em React + TypeScript |
| `apps/server` | API (FastAPI) e workers de processamento (Celery) |
| `contracts` | Contrato OpenAPI compartilhado entre backend e frontend |
| `infra` | Infraestrutura como código: Terraform, Docker e segredos no Infisical |
| `docs` | Requisitos, stack, modelos de documento, LGPD e operação |

!!! tip "Esta documentação acompanha o código"
    As páginas de cada módulo são lidas direto do repositório a cada alteração na `main`.
    Para corrigir algo, edite o arquivo Markdown correspondente — o link
    **"Editar"** no topo de cada página leva até ele.
