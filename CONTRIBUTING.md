# Como contribuir

As convenções do DocFlow para branches, commits, testes e pull requests. Para preparar
a máquina, comece pelo [Guia de desenvolvimento local](docs/guia-desenvolvimento-local.md);
para escrever documentação, siga o [guia de estilo](docs/guia-de-estilo-documentacao.md).

## Fluxo de trabalho

A `main` é sempre estável: cada push nela faz deploy em **produção**.

1. Ache a issue no backlog (`docs/backlog-issues.md`) ou nas issues do GitHub.
2. Crie uma branch a partir da `main` atualizada.
3. Desenvolva com testes — no domínio, escreva o teste antes (veja [TDD no domínio](#tdd-no-domínio)).
4. Faça commits pequenos, no padrão Conventional Commits.
5. Abra um pull request para a `main`, preenchendo o template.

## Branches

```text
<tipo>/<id-da-issue>-<descricao-curta>
```

O ID da issue vai em minúsculas e a descrição em `kebab-case`. Sem issue, use só a
descrição (`fix/document-editor-and-pdf-export`).

| Prefixo | Uso | Exemplo |
| :--- | :--- | :--- |
| `feat/` | Funcionalidade de produto ou de infraestrutura | `feat/be-04-cadastro-instituicao` |
| `fix/` | Correção de bug | `fix/fe-06-retomada-upload-multipart` |
| `docs/` | Documentação | `docs/doc-03-adr-monorepo` |
| `chore/` | Configuração, refatoração estrutural ou dependências | `chore/doc-01-estrutura-monorepo` |
| `ci/` | Workflows do GitHub Actions | `ci/sonarqube-coverage` |
| `test/` | Só testes | `test/be-03-isolamento-multi-tenant` |
| `sec/` | Segurança e endurecimento | `sec/be-05-rate-limit-login` |
| `spike/` | Investigação ou prova de conceito | `spike/doc-06-comparativo-provedores-ia` |

## Commits

Seguimos o [Conventional Commits 1.0.0](https://www.conventionalcommits.org/pt-br/v1.0.0/):

```text
<tipo>(<escopo>): <descrição curta>

[corpo opcional: por que a mudança foi feita]

[rodapé opcional: Refs: BE-04, Closes #12, BREAKING CHANGE: ...]
```

**Tipos:** `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `perf`, `ci`, `build`
(Dockerfiles e empacotamento) e `revert`.

**Escopos:** a área afetada — por exemplo `web`, `server`, `documents`, `media`, `llm`,
`evals`, `contracts`, `infra`, `hub` ou `monorepo`.

- Escreva em português, começando com minúscula e sem ponto final.
- Limite a primeira linha a 72 caracteres.
- Cite a issue no rodapé (`Refs: BE-04`), quando houver.

```text
feat(documents): exporta documentos em DOCX e PDF

Gera o arquivo no worker da fila cpu com LibreOffice e devolve uma URL
assinada quando o job termina.

Refs: BE-18, WK-10
```

## Pull requests

- **Uma issue por pull request**, sempre que possível.
- **Título** no padrão de commit (`feat(web): …`) ou `[ID] Descrição`.
- **Descrição** com todas as seções do template: contexto, issue, mudanças e como
  testar.
- **Documentação no mesmo pull request** da mudança de comportamento (veja o
  [guia de estilo](docs/guia-de-estilo-documentacao.md)).
- **Segredos nunca.** Nada de chaves, senhas reais, `.env` ou `.tfstate`. Variáveis
  novas entram no `.env.example` e, se forem de produção, em
  [Variáveis e segredos](infra/docs/variaveis-e-segredos.md).
- **Antes do merge:** todos os checks do CI verdes e pelo menos uma aprovação de outra
  pessoa do time.

> [!WARNING]
> Nunca renomeie nem reescreva uma migração do Alembic que já está na `main`: o deploy
> gravou o identificador dela no banco de produção.

## Código

- Respeite o [`.editorconfig`](.editorconfig).
- **Frontend:** rode `make web-check` antes do pull request (formatação, lint, tipos,
  testes e build).
- **Backend:** rode `make server-check`.
  - O domínio (`docflow/domain`) não importa `api`, `application`, `core` nem `infra` —
    o `lint-imports` reprova.
  - Todo acesso a dados de negócio respeita o isolamento por `institution_id` (veja
    [Multi-tenancy](apps/server/docs/multi-tenancy.md)).
- **Infraestrutura:** rode `make -C infra check` e siga o `infra/AGENTS.md`.

### TDD no domínio

Para cada regra de negócio:

1. **Vermelho:** escreva um teste que descreva a regra e falhe.
2. **Verde:** implemente só o necessário para ele passar.
3. **Refatore:** melhore nomes e estrutura com todos os testes passando.

Os testes do domínio não dependem de FastAPI, banco, rede ou infraestrutura. Use
`pytest` para casos determinísticos, `pytest-asyncio` para código assíncrono e
`hypothesis` para propriedades que valem para muitas entradas.

> [!NOTE]
> O Pytest exige pelo menos 80% de cobertura de todo o pacote `docflow`. Cobertura não
> substitui testar as regras e os casos-limite.

```bash
cd apps/server
poetry install
poetry run pytest --cov=docflow --cov-report=term-missing
poetry run ruff check src tests
poetry run mypy src
poetry run lint-imports
```
