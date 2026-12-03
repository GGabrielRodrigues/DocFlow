# Contratos

O contrato entre o backend (`apps/server`) e o frontend (`apps/web`): a especificação
OpenAPI da API, gerada a partir do código, e a documentação das convenções.

- [`openapi.json`](openapi.json) — a especificação OpenAPI 3.1.
- [Contrato da API](docs/contrato-api.md) — convenções, autenticação, erros, paginação
  e o catálogo de endpoints.

## Como o contrato é gerado e usado

```mermaid
flowchart LR
  S["Rotas FastAPI<br/>apps/server"] -->|docflow-openapi| O["contracts/openapi.json"]
  O -->|generate:api| T["api-schema.gen.ts<br/>apps/web/src/lib"]
  T --> C["api-client.ts"]
```

1. Depois de mudar uma rota ou um schema no backend, regenere a especificação:

   ```bash
   cd apps/server
   poetry run docflow-openapi
   ```

2. Regenere os tipos do frontend:

   ```bash
   npm --prefix apps/web run generate:api
   ```

   Isso reescreve `apps/web/src/lib/api-schema.gen.ts`, que o cliente escrito à mão
   (`api-client.ts`) usa para tipar as chamadas.

> [!IMPORTANT]
> O CI confere os dois passos: `docflow-openapi --check` reprova o pull request se o
> `openapi.json` estiver desatualizado em relação ao backend, e
> `generate:api:check` faz o mesmo com os tipos do frontend. Faça commit dos arquivos
> gerados junto com a mudança.
