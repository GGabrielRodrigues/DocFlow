import { useMemo, useState } from "react"
import { Icon } from "@/components/Icon"
import { Button, DataTable, EmptyState, PageHeader } from "@/components/ui"
import { formatDateTime } from "@/lib/formatters"
import { ApiProblemError } from "@/lib/http-client"
import { useQuery } from "@/lib/query"
import type { AuditPeriod } from "./AuditPage"
import {
  AUDIT_ACTION_GROUPS,
  AUDIT_QUERY_KEY,
  AUDIT_RESOURCE_GROUPS,
  type ApiAuditFilters,
  type ApiAuditPage,
  type AuditUserOption,
  fetchApiAuditPage,
  fetchApiAuditUsers,
} from "./audit-api"

const INITIAL_FILTERS: ApiAuditFilters = {
  action: "",
  resourceType: "",
  userId: "",
  period: "Todo o período",
}

function describeLoadError(error: unknown): string {
  if (error instanceof ApiProblemError) {
    if (error.status === 403) {
      return "Apenas o administrador da instituição pode consultar a auditoria."
    }
    const suffix = error.requestId ? ` (código: ${error.requestId})` : ""
    return `${error.message}${suffix}`
  }
  return "Não foi possível carregar a trilha de auditoria."
}

/**
 * Trilha de auditoria pela API real (FE-22): filtros e paginação feitos pelo
 * servidor em `GET /api/v1/audit`. A instituição vem do token do administrador.
 */
export function ApiAuditPage() {
  const [filters, setFilters] = useState<ApiAuditFilters>(INITIAL_FILTERS)
  const [page, setPage] = useState(1)

  // A chave precisa ser estável entre renderizações (o `useQuery` local a usa
  // como dependência): só muda quando filtros ou página mudam.
  const logsKey = useMemo(
    () => [
      ...AUDIT_QUERY_KEY,
      "logs",
      filters.action,
      filters.resourceType,
      filters.userId,
      filters.period,
      page,
    ],
    [filters, page],
  )
  const usersKey = useMemo(() => [...AUDIT_QUERY_KEY, "users"], [])

  const logsQuery = useQuery<ApiAuditPage>({
    queryKey: logsKey,
    queryFn: () => fetchApiAuditPage(filters, page),
  })
  const usersQuery = useQuery<AuditUserOption[]>({
    queryKey: usersKey,
    queryFn: fetchApiAuditUsers,
  })

  const users = usersQuery.data ?? []
  const items = logsQuery.data?.items ?? []
  const total = logsQuery.data?.total ?? 0
  const totalPages = Math.max(1, logsQuery.data?.totalPages ?? 1)
  const currentPage = Math.min(page, totalPages)

  function updateFilter<K extends keyof ApiAuditFilters>(
    key: K,
    value: ApiAuditFilters[K],
  ) {
    setFilters((current) => ({ ...current, [key]: value }))
    setPage(1)
  }

  function userName(userId: string | null): string {
    if (!userId) return "Sistema"
    return users.find((user) => user.id === userId)?.name ?? "Usuário"
  }

  return (
    <>
      <PageHeader
        eyebrow="AUDITORIA"
        title="Registro de atividades"
        description="Histórico imutável e rastreável das ações realizadas nesta instituição."
      />
      <section className="panel">
        <div className="toolbar">
          <div className="toolbar__controls">
            <span className="select-wrap">
              <select
                aria-label="Filtrar auditoria por ação"
                className="input toolbar__select"
                value={filters.action}
                onChange={(event) => updateFilter("action", event.target.value)}
              >
                <option value="">Todas as ações</option>
                {AUDIT_ACTION_GROUPS.map((group) => (
                  <optgroup key={group.category} label={group.category}>
                    {group.options.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
              <Icon name="chevron" size={14} />
            </span>

            <span className="select-wrap">
              <select
                aria-label="Filtrar auditoria por usuário"
                className="input toolbar__select"
                value={filters.userId}
                onChange={(event) => updateFilter("userId", event.target.value)}
              >
                <option value="">Todos os usuários</option>
                {users.map((user) => (
                  <option key={user.id} value={user.id}>
                    {user.name}
                  </option>
                ))}
              </select>
              <Icon name="chevron" size={14} />
            </span>

            <span className="select-wrap">
              <select
                aria-label="Filtrar auditoria por categoria"
                className="input toolbar__select"
                value={filters.resourceType}
                onChange={(event) =>
                  updateFilter("resourceType", event.target.value)
                }
              >
                <option value="">Todas as categorias</option>
                {AUDIT_RESOURCE_GROUPS.map((group) => (
                  <optgroup key={group.category} label={group.category}>
                    {group.options.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
              <Icon name="chevron" size={14} />
            </span>

            <span className="select-wrap">
              <select
                aria-label="Filtrar auditoria por período"
                className="input toolbar__select"
                value={filters.period}
                onChange={(event) =>
                  updateFilter("period", event.target.value as AuditPeriod)
                }
              >
                <option value="Todo o período">Todo o período</option>
                <option value="Hoje">Hoje</option>
                <option value="Últimos 7 dias">Últimos 7 dias</option>
                <option value="Últimos 30 dias">Últimos 30 dias</option>
              </select>
              <Icon name="chevron" size={14} />
            </span>
          </div>
        </div>

        {logsQuery.error ? (
          <div className="form-alert" role="alert">
            {describeLoadError(logsQuery.error)}
          </div>
        ) : null}

        <DataTable
          caption="Histórico de auditoria da instituição"
          headers={["Data e hora", "Usuário", "Categoria", "Ação", "Detalhes"]}
          hasRows={items.length > 0}
          emptyState={
            logsQuery.isLoading ? (
              <p className="muted" role="status">
                Carregando eventos de auditoria...
              </p>
            ) : (
              <EmptyState
                title="Nenhuma atividade registrada"
                description="Ajuste os filtros de auditoria ou realize ações na plataforma."
              />
            )
          }
        >
          {items.map((item) => (
            <tr key={item.id}>
              <td>{formatDateTime(item.date)}</td>
              <td>
                <strong>{userName(item.userId)}</strong>
              </td>
              <td>{item.category}</td>
              <td>{item.actionLabel}</td>
              <td>{item.detail}</td>
            </tr>
          ))}
        </DataTable>

        <div className="pagination-bar">
          <span>
            Exibindo <strong>{items.length}</strong> de <strong>{total}</strong>{" "}
            eventos · Trilha de auditoria imutável
          </span>
          {totalPages > 1 && (
            <div className="pagination-bar__buttons">
              <Button
                variant="secondary"
                disabled={currentPage <= 1 || logsQuery.isLoading}
                onClick={() => setPage(Math.max(1, currentPage - 1))}
              >
                Anterior
              </Button>
              <span>
                Página {currentPage} de {totalPages}
              </span>
              <Button
                variant="secondary"
                disabled={currentPage >= totalPages || logsQuery.isLoading}
                onClick={() => setPage(Math.min(totalPages, currentPage + 1))}
              >
                Próxima
              </Button>
            </div>
          )}
        </div>
      </section>
    </>
  )
}
