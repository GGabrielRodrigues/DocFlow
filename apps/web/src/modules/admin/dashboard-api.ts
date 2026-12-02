import { docflowTypedApi } from "@/lib/api-client"
import type {
  DashboardActivity,
  DashboardProcessingJob,
  DashboardSummaryResponse,
} from "@/lib/api-schema.gen"
import type { DocumentStatus, MediaStatus } from "@/lib/types"
import { auditActionLabel, describeAuditDetails } from "./audit-api"

/**
 * Integração do painel da instituição com a API real (FE-22).
 *
 * `GET /api/v1/dashboard/summary` já devolve os números no escopo do usuário: o
 * administrador vê a instituição inteira; os demais, os próprios documentos (e os
 * em validação), as mídias acessíveis, os jobs que solicitaram e a própria atividade.
 * Consumo de cotas ainda não vem da API (BE-20).
 */

export const DASHBOARD_QUERY_KEY = ["api", "dashboard", "summary"] as const

type ApiDocumentStatus = keyof DashboardSummaryResponse["documents_by_status"]

const DOCUMENT_STATUS_LABELS: Record<ApiDocumentStatus, DocumentStatus> = {
  DRAFT: "Rascunho",
  IN_VALIDATION: "Em validação",
  APPROVED: "Aprovado",
  RETURNED: "Devolvido",
}

const JOB_TYPE_LABELS: Record<string, string> = {
  METADATA_EXTRACTION: "Validação da mídia",
  TRANSCRIPTION: "Transcrição",
  VIDEO_COMPRESSION: "Compressão de vídeo",
  DOCUMENT_GENERATION: "Geração de documento",
  DOCUMENT_REVIEW: "Revisão de documento",
  DOCUMENT_EXPORT: "Exportação de documento",
}

const JOB_STATE_LABELS: Record<string, MediaStatus> = {
  QUEUED: "Na fila",
  PROCESSING: "Em processamento",
}

export interface ApiDashboardJob {
  id: string
  typeLabel: string
  resourceName: string
  status: MediaStatus
  progressPercent: number
}

export interface ApiDashboardActivity {
  id: string
  actionLabel: string
  detail: string
  userName: string
  date: string
}

export interface ApiDashboardSummary {
  documentsByStatus: Record<DocumentStatus, number>
  documentsTotal: number
  mediaTotal: number
  mediaProcessing: number
  jobsInProgress: number
  processingJobs: ApiDashboardJob[]
  recentActivity: ApiDashboardActivity[]
  /** `institution` para o administrador; `user` quando a atividade é só do usuário. */
  activityScope: "institution" | "user"
}

export function mapDashboardJob(job: DashboardProcessingJob): ApiDashboardJob {
  return {
    id: job.id,
    typeLabel: JOB_TYPE_LABELS[job.type] ?? job.type,
    resourceName: job.resource_name ?? "Recurso sem nome",
    status: JOB_STATE_LABELS[job.state] ?? "Em processamento",
    progressPercent: job.progress_percent,
  }
}

export function mapDashboardActivity(
  item: DashboardActivity,
): ApiDashboardActivity {
  return {
    id: item.id,
    actionLabel: auditActionLabel(item.action),
    detail: describeAuditDetails(item.details),
    userName: item.user_name ?? (item.user_id ? "Usuário" : "Sistema"),
    date: item.created_at,
  }
}

export function mapDashboardSummary(
  summary: DashboardSummaryResponse,
): ApiDashboardSummary {
  const documentsByStatus = {} as Record<DocumentStatus, number>
  const statuses = Object.keys(DOCUMENT_STATUS_LABELS) as ApiDocumentStatus[]
  for (const status of statuses) {
    documentsByStatus[DOCUMENT_STATUS_LABELS[status]] =
      summary.documents_by_status[status]
  }
  return {
    documentsByStatus,
    documentsTotal: summary.documents_total,
    mediaTotal: summary.media_total,
    mediaProcessing: summary.media_processing,
    jobsInProgress: summary.jobs_in_progress,
    processingJobs: summary.processing_jobs.map(mapDashboardJob),
    recentActivity: summary.recent_activity.map(mapDashboardActivity),
    activityScope: summary.activity_scope,
  }
}

export async function fetchApiDashboardSummary(): Promise<ApiDashboardSummary> {
  return mapDashboardSummary(await docflowTypedApi.dashboard.getSummary())
}
