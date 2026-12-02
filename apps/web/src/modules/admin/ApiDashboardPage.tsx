import { useEffect, useRef } from "react"
import { Icon } from "@/components/Icon"
import { Badge, Button, PageHeader, Stat } from "@/components/ui"
import { firstName, relativeDate } from "@/lib/formatters"
import { ApiProblemError } from "@/lib/http-client"
import { useQuery, useQueryClient } from "@/lib/query"
import type { DocumentStatus, Institution, Page, User } from "@/lib/types"
import {
  type ApiDashboardSummary,
  DASHBOARD_QUERY_KEY,
  fetchApiDashboardSummary,
} from "./dashboard-api"

const DOCUMENT_STATUSES: DocumentStatus[] = [
  "Rascunho",
  "Em validação",
  "Aprovado",
  "Devolvido",
]

export interface ApiDashboardPageProps {
  user: User
  institution: Institution
  onNavigate: (page: Page) => void
}

function describeLoadError(error: unknown): string {
  if (error instanceof ApiProblemError) {
    const suffix = error.requestId ? ` (código: ${error.requestId})` : ""
    return `${error.message}${suffix}`
  }
  return "Não foi possível carregar os indicadores do painel."
}

/**
 * Painel da instituição pela API real (FE-22): `GET /api/v1/dashboard/summary`.
 * Os números já vêm no escopo do usuário (instituição inteira para o administrador).
 */
export function ApiDashboardPage({
  user,
  institution,
  onNavigate,
}: ApiDashboardPageProps) {
  const queryClient = useQueryClient()
  const summaryQuery = useQuery<ApiDashboardSummary>({
    queryKey: DASHBOARD_QUERY_KEY,
    queryFn: fetchApiDashboardSummary,
  })

  // Ao voltar para o painel, atualiza os números em vez de mostrar o cache antigo.
  const refreshedOnMount = useRef(false)
  useEffect(() => {
    if (refreshedOnMount.current) return
    refreshedOnMount.current = true
    if (queryClient.getQueryData(DASHBOARD_QUERY_KEY) !== undefined) {
      void summaryQuery.refetch().catch(() => undefined)
    }
  }, [queryClient, summaryQuery])

  const summary = summaryQuery.data
  const byStatus = summary?.documentsByStatus
  const pending = byStatus?.["Em validação"] ?? 0
  const isLoading = summaryQuery.isLoading && !summary

  return (
    <>
      <PageHeader
        eyebrow="PAINEL DA INSTITUIÇÃO"
        title={`Bom dia, ${firstName(user.name)}.`}
        description={`Acompanhe o que está acontecendo na ${institution.name}.`}
        action={
          <Button icon="plus" onClick={() => onNavigate("create")}>
            Novo documento
          </Button>
        }
      />

      {summaryQuery.error ? (
        <div className="form-alert" role="alert">
          {describeLoadError(summaryQuery.error)}
        </div>
      ) : null}

      <div className="stats" aria-busy={isLoading}>
        <Stat
          icon="file"
          label="Documentos"
          value={summary?.documentsTotal ?? 0}
          note={
            summary?.activityScope === "user"
              ? "Seus e em validação"
              : "Total da instituição"
          }
        />
        <Stat
          icon="clock"
          label="Em validação"
          value={pending}
          note={pending ? "Aguardando análise" : "Nenhuma pendência"}
          accent="amber"
        />
        <Stat
          icon="video"
          label="Mídias em fila"
          value={summary?.mediaProcessing ?? 0}
          note={`${summary?.mediaTotal ?? 0} gravações no total`}
          accent="violet"
        />
        <Stat
          icon="check"
          label="Aprovados"
          value={byStatus?.Aprovado ?? 0}
          note={`${summary?.jobsInProgress ?? 0} processamentos em andamento`}
          accent="green"
        />
      </div>

      <div className="dashboard-grid">
        <section className="panel">
          <div className="panel__header">
            <div>
              <h2>Documentos por status</h2>
              <p>Distribuição atual dos documentos</p>
            </div>
            <button
              type="button"
              className="text-link"
              onClick={() => onNavigate("documents")}
            >
              Ver todos <Icon name="arrow" size={15} />
            </button>
          </div>

          <div
            className="status-breakdown"
            role="group"
            aria-label="Documentos por status"
          >
            {DOCUMENT_STATUSES.map((status) => (
              <div className="status-pill" key={status}>
                <strong>
                  {String(byStatus?.[status] ?? 0).padStart(2, "0")}
                </strong>
                <span>{status}</span>
              </div>
            ))}
          </div>
        </section>

        <div className="form-stack">
          <section className="panel">
            <div className="panel__header">
              <div>
                <h2>Processamentos em andamento</h2>
                <p>Fila assíncrona de gravações, transcrições e documentos</p>
              </div>
              <button
                type="button"
                className="text-link"
                onClick={() => onNavigate("media")}
              >
                Biblioteca <Icon name="arrow" size={15} />
              </button>
            </div>
            <div className="document-list">
              {summary?.processingJobs.map((job) => (
                <div className="document-row" key={job.id}>
                  <span className="document-row__icon" aria-hidden="true">
                    <Icon name="video" />
                  </span>
                  <span className="document-row__main">
                    <strong>{job.resourceName}</strong>
                    <small>
                      {job.typeLabel} · {job.progressPercent}%
                    </small>
                  </span>
                  <Badge status={job.status} />
                </div>
              ))}
              {summary && !summary.processingJobs.length && (
                <p className="empty-line">Nenhum processamento em andamento.</p>
              )}
            </div>
          </section>

          <section className="panel">
            <div className="panel__header">
              <div>
                <h2>Atividade recente</h2>
                <p>
                  {summary?.activityScope === "user"
                    ? "Suas ações registradas em auditoria"
                    : "Ações registradas em auditoria"}
                </p>
              </div>
            </div>
            <div className="timeline">
              {summary?.recentActivity.slice(0, 5).map((item) => (
                <div className="timeline__item" key={item.id}>
                  <span className="timeline__dot" />
                  <div>
                    <strong>{item.actionLabel}</strong>
                    <p>{item.detail}</p>
                    <small>
                      {item.userName} · {relativeDate(item.date)}
                    </small>
                  </div>
                </div>
              ))}
              {summary && !summary.recentActivity.length && (
                <p className="empty-line">As atividades aparecerão aqui.</p>
              )}
            </div>
          </section>
        </div>
      </div>
    </>
  )
}
