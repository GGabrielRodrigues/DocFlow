# Arquitetura do frontend

Como a aplicação web do DocFlow (`apps/web`) está organizada: as bibliotecas que usa,
a divisão do código em módulos, a conversa com a API e as regras de segurança. Leia
antes de criar uma tela nova ou mudar a integração com o backend.

## Stack

| Peça | Escolha |
| :--- | :--- |
| Interface | React 19 com TypeScript |
| Build e servidor de desenvolvimento | Vite, na porta `8443` |
| Estilo | Tailwind CSS v4, com tokens globais em `src/index.css` |
| Testes | Vitest e Testing Library; Playwright nos testes de ponta a ponta |
| Lint e formatação | oxlint e oxfmt |

As únicas dependências de execução são `react` e `react-dom`. Roteamento, cache de
dados e cliente HTTP são implementações pequenas do próprio projeto, em `src/lib`:

| Arquivo | Papel |
| :--- | :--- |
| `router.tsx` | Roteamento da SPA e proteção de rotas por perfil |
| `query.tsx` | Cache de requisições com `useQuery` e `useMutation`, no estilo do TanStack Query |
| `http-client.ts` | Requisições à API e erros no formato Problem Details (RFC 9457) |
| `api-schema.gen.ts` | Tipos e chamadas da API, gerados do contrato OpenAPI |
| `api-session.ts` | Tokens de acesso e renovação da sessão |
| `env.ts` | Leitura e validação das variáveis `VITE_*` |

## Organização do código

O código fica em `src/`, dividido por área da interface:

```text
src/
├── app/            Shell da aplicação: layout, navegação e montagem das páginas
├── modules/
│   ├── auth/         Login, cadastro de instituição e recuperação de senha
│   ├── media/        Envio de mídias, biblioteca e compressão de vídeo
│   ├── transcripts/  Player sincronizado com o editor de trechos e falantes
│   ├── templates/    Catálogo e editor de modelos de documento
│   ├── documents/    Geração por IA, revisão de campos, validação e exportação
│   └── admin/        Painel, usuários, instituição, auditoria e privacidade
├── components/     Componentes compartilhados (botões, campos, ícones)
└── lib/            Infraestrutura da aplicação (tabela acima)
```

Cada módulo concentra suas telas e o acesso à API daquela área — `media-api.ts`,
`documents-api.ts` e assim por diante.

## Dados reais ou simulados

A aplicação roda contra a API de verdade ou contra dados simulados no navegador, o que
permite demonstrar e testar as telas sem backend. Em desenvolvimento, a variável
`VITE_DATA_SOURCE` escolhe o modo (`api` ou `mock`); sem ela, usa a API. Os testes usam
os dados simulados por padrão, e o build de produção sempre usa a API, mesmo que a
variável esteja definida.

Por isso várias telas têm duas versões: a que fala com a API (`ApiDocumentsPage.tsx`)
e a de demonstração (`DocumentsPage.tsx`), que compartilham os componentes de
apresentação.

## Integração com a API

- **Cliente tipado.** `npm run generate:api` lê o
  [`contracts/openapi.json`](../../../contracts/openapi.json) e gera
  `src/lib/api-schema.gen.ts`. O CI roda `npm run generate:api:check` e falha se o
  arquivo gerado estiver desatualizado — uma mudança na API aparece como erro de tipo
  no frontend, não como bug em produção.
- **Jobs demorados** (transcrição, geração, exportação) são acompanhados por polling.
  O módulo de mídia também sabe usar Server-Sent Events, desligado por padrão.
- **Envio de mídias** vai direto do navegador para o armazenamento: o arquivo é
  dividido em partes de 50 MB, enviadas com até 3 em paralelo para URLs assinadas pela
  API, com retomada se a conexão cair. Os detalhes estão em
  [Upload de mídias grandes](../../server/docs/upload-multipart.md).

## Segurança

- **Nenhum segredo no navegador.** Variáveis `VITE_*` vão para o código publicado e só
  podem conter configuração pública, como `VITE_API_BASE_URL`. Chaves de IA e
  credenciais de armazenamento existem apenas no backend.
- **Sessão.** O token de acesso fica só em memória. O token de renovação fica em
  memória e no `sessionStorage`, para sobreviver a um F5 — fechar a aba encerra a
  sessão. Nada vai para o `localStorage`.
- **Senhas** nunca são guardadas no estado da aplicação nem no navegador.

## Acessibilidade

A interface é toda em português e segue a WCAG 2.1 nível AA: navegação por teclado,
contraste adequado e atributos ARIA nos componentes interativos. Os testes de
componentes consultam a tela por papel e rótulo acessível (`getByRole`,
`getByLabelText`), o que ajuda a manter esses atributos corretos.

## Referências

- Requisitos: RNF-10, RNF-11
- Issues: FE-01, FE-03, FE-18
