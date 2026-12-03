# Multi-tenancy

Como o DocFlow garante que os dados de uma instituição nunca apareçam para outra — no
banco, nos workers e no armazenamento de arquivos. Leia antes de criar uma tabela, um
endpoint ou uma tarefa assíncrona.

## A decisão

Todas as instituições compartilham o mesmo banco e as mesmas tabelas. Cada registro
carrega a coluna `institution_id`, e o isolamento é garantido em duas camadas
independentes:

1. **Na aplicação**, toda consulta filtra por `institution_id`.
2. **No PostgreSQL**, políticas de Row-Level Security (RLS) bloqueiam qualquer linha de
   outra instituição, mesmo que a consulta esqueça o filtro.

As alternativas consideradas:

| Alternativa | Decisão | Por quê |
| :--- | :--- | :--- |
| Um schema ou banco por instituição | Descartada | Cada migração teria de rodar uma vez por instituição, e conexões e memória cresceriam com o número de clientes — caro num servidor próprio. |
| Só o filtro na aplicação | Insuficiente | Basta um `where` esquecido numa consulta nova para vazar dados. |
| Filtro na aplicação **e** RLS no banco | Adotada | Um único schema, migrações simples, e o banco como segunda barreira. |

## Como funciona numa requisição

```mermaid
sequenceDiagram
  autonumber
  participant U as Usuário
  participant A as API
  participant PG as PostgreSQL

  U->>A: Requisição com token de acesso
  A->>A: Lê a instituição do usuário autenticado
  A->>PG: set_config('app.current_institution_id', ...)
  A->>PG: SELECT ... WHERE institution_id = ...
  PG->>PG: Política RLS confere a instituição de cada linha
  PG-->>A: Só linhas da instituição
```

### Filtro na aplicação

Toda tabela de negócio — usuários, mídias, transcrições, modelos, documentos, jobs,
auditoria e consumo — tem a coluna `institution_id`, e os endpoints filtram por ela
em toda leitura, alteração e exclusão. O
[`TenantRepository`](../src/docflow/infra/database/repository.py) oferece esse filtro
pronto para repositórios novos.

Um recurso de outra instituição responde `404 Not Found`, e não `403`: a API não
confirma sequer que o registro existe.

### RLS no PostgreSQL

As migrações habilitam e forçam o RLS em cada tabela com `institution_id`, com uma
política que compara a coluna com a configuração da transação:

```sql
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_policy ON documents
  USING (institution_id::text = current_setting('app.current_institution_id', true))
  WITH CHECK (institution_id::text = current_setting('app.current_institution_id', true));
```

No início de cada transação, a API define a instituição atual:

```sql
SELECT set_config('app.current_institution_id', '<institution_id>', true);
```

O `true` no fim restringe o valor à transação corrente, como um `SET LOCAL`. Sem essa
configuração, a política não deixa passar nenhuma linha.

> [!NOTE]
> **Modelos padrão do sistema** são a exceção: têm `institution_id` nulo e qualquer
> instituição pode lê-los. Criar, alterar e excluir modelos continua restrito à
> própria instituição. As tabelas `templates` e `template_versions` usam políticas
> separadas por operação para isso.

> [!IMPORTANT]
> O RLS só existe no PostgreSQL. Os testes automatizados rodam em SQLite, onde as
> políticas não são criadas — eles verificam o filtro da aplicação, não o RLS.

## Nos workers

As tarefas do Celery seguem o mesmo isolamento da API:

1. O job é criado no banco já vinculado à instituição.
2. A tarefa recebe o `institution_id` junto com o `job_id`.
3. Ao abrir a transação, o worker executa o mesmo `set_config` antes de qualquer
   consulta.

## No armazenamento

No Silo, toda chave de objeto começa pelo `institution_id`, nos três buckets
(`media-raw`, `media-processed` e `documents`):

```text
<institution_id>/<media_id>/<arquivo>
<institution_id>/documents/<document_id>/exports/<versão>/<job_id>.pdf
```

O navegador nunca acessa um bucket diretamente. Para enviar ou baixar um arquivo, a API
gera uma URL assinada e temporária, só depois de confirmar que o recurso pertence à
instituição do usuário.

## Testando o isolamento

Todo recurso novo precisa de testes que confirmem que:

1. Um usuário da instituição A que busca, altera ou exclui um recurso da instituição B
   recebe `404`.
2. As listagens da instituição A nunca trazem registros da instituição B.

Os testes de auditoria, instituições e cotas seguem esse padrão e servem de exemplo.

## Referências

- Regras e requisitos: RN-01, RNF-05, RNF-06, RF-16
- Issues: BE-03
