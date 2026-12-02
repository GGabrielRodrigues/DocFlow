import { type AuditListQuery, docflowTypedApi } from "@/lib/api-client"
import type { AuditLogItemResponse } from "@/lib/api-schema.gen"
import type { AuditCategory, AuditPeriod } from "./AuditPage"

/**
 * Integração da trilha de auditoria com a API real (FE-22).
 *
 * Filtros aceitos por `GET /api/v1/audit`: `action`, `resource_type`, `user_id`,
 * `start_date`, `end_date`, `page` e `page_size` (todos por igualdade exata).
 * A API não tem busca textual: em modo API a busca livre dá lugar ao filtro por ação.
 */

export type AuditScreenCategory = Exclude<AuditCategory, "Todas as categorias"> | "Outros"

export interface ApiAuditEntry {
  id: string
  userId: string | null
  action: string
  actionLabel: string
  category: AuditScreenCategory
  detail: string
  date: string
}

export interface ApiAuditPage {
  items: ApiAuditEntry[]
  total: number
  page: number
  totalPages: number
}

export interface ApiAuditFilters {
  action: string
  resourceType: string
  userId: string
  period: AuditPeriod
}

export interface AuditUserOption {
  id: string
  name: string
}

export const AUDIT_QUERY_KEY = ["api", "audit"] as const

export const AUDIT_PAGE_SIZE = 20

/** `GET /api/v1/users` aceita no máximo 100 itens por página. */
export const AUDIT_USERS_PAGE_SIZE = 100

/**
 * Valores legados de `AuditAction` que nenhum caso de uso grava (BE-29 trocou
 * `login`/`logout`/`upload`/`delete` por `auth.*` e `media.*`). Mantêm o rótulo
 * para exibir registros antigos, mas ficam fora do filtro por ação para não
 * duplicar opções que nunca retornam resultado.
 */
const LEGACY_ACTION_LABELS: Record<string, string> = {
  login: "Acesso realizado",
  logout: "Sessão encerrada",
  upload: "Mídia enviada",
  doc_create: "Documento criado",
  doc_edit: "Documento editado",
  approve: "Documento aprovado",
  return: "Documento devolvido",
  export: "Exportação realizada",
  delete: "Exclusão realizada",
}

/** Ações gravadas hoje pelo backend e os rótulos exibidos na tela. */
const ACTION_LABELS: Record<string, string> = {
  // Autenticação
  "auth.login_succeeded": "Acesso realizado",
  "auth.login_failed": "Tentativa de acesso recusada",
  "auth.logged_out": "Sessão encerrada",
  // Mídia
  "media.uploaded": "Mídia enviada",
  "media.deleted": "Mídia excluída",
  "media.expired": "Mídia expirada pela política de retenção",
  // Equipe e instituição (`AuditAction` sem prefixo)
  user_create: "Usuário criado",
  user_update: "Usuário atualizado",
  institution_update: "Dados da instituição atualizados",
  // Documentos
  "document.created": "Documento criado",
  "document.generated": "Documento gerado",
  "document.edited": "Documento editado",
  "document.field_completed": "Campo do documento preenchido",
  "document.section_regenerated": "Seção do documento regenerada",
  "document.reviewed": "Documento revisado",
  "document.submitted_for_validation": "Documento enviado para validação",
  "document.approved": "Documento aprovado",
  "document.returned": "Documento devolvido",
  "document.version_restored": "Versão do documento restaurada",
  "document.export_requested": "Exportação do documento solicitada",
  "document.exported": "Documento exportado",
  // Transcrições
  "transcript.segment_updated": "Trecho da transcrição editado",
  "transcript.speaker_renamed": "Locutor renomeado",
  "transcript.speakers_merged": "Locutores mesclados",
  // Modelos
  "template.created": "Modelo criado",
  "template.metadata_updated": "Modelo atualizado",
  "template.version_published": "Nova versão do modelo publicada",
  "template.deactivated": "Modelo desativado",
  // Instituição
  "institution.ai_processing_consent_changed":
    "Consentimento de processamento por IA alterado",
  "institution.document_approval_policy_changed":
    "Política de aprovação de documentos alterada",
  // LGPD (BE-21)
  "lgpd.data_subject_exported": "Dados de titular exportados (LGPD)",
  "lgpd.data_subject_deleted": "Dados de titular anonimizados (LGPD)",
}

/** `resource_type` gravado pelo backend → categoria da tela. */
const RESOURCE_CATEGORIES: Record<string, AuditScreenCategory> = {
  auth: "Autenticação",
  session: "Autenticação",
  media: "Mídia",
  transcript: "Mídia",
  document: "Documento",
  template: "Instituição e Equipe",
  user: "Instituição e Equipe",
  institution: "Instituição e Equipe",
}

const ACTION_CATEGORIES: Record<string, AuditScreenCategory> = {
  login: "Autenticação",
  logout: "Autenticação",
  upload: "Mídia",
  institution_update: "Instituição e Equipe",
  "lgpd.data_subject_exported": "Instituição e Equipe",
  "lgpd.data_subject_deleted": "Instituição e Equipe",
}

export interface AuditFilterOption {
  value: string
  label: string
}

export interface AuditFilterGroup {
  category: AuditScreenCategory
  options: AuditFilterOption[]
}

/**
 * Filtro de categoria em modo API: a API filtra por um único `resource_type`,
 * então cada categoria da tela vira um grupo com os tipos de recurso que o
 * backend realmente grava.
 */
export const AUDIT_RESOURCE_GROUPS: AuditFilterGroup[] = [
  {
    category: "Autenticação",
    options: [{ value: "auth", label: "Acessos e sessões" }],
  },
  {
    category: "Documento",
    options: [{ value: "document", label: "Documentos" }],
  },
  {
    category: "Mídia",
    options: [
      { value: "media", label: "Mídias" },
      { value: "transcript", label: "Transcrições" },
    ],
  },
  {
    category: "Instituição e Equipe",
    options: [
      { value: "user", label: "Usuários" },
      { value: "template", label: "Modelos" },
      { value: "institution", label: "Dados da instituição" },
    ],
  },
]

const ACTION_GROUP_ORDER: AuditScreenCategory[] = [
  "Autenticação",
  "Mídia",
  "Documento",
  "Instituição e Equipe",
  "Outros",
]

function categoryOfAction(action: string): AuditScreenCategory {
  if (ACTION_CATEGORIES[action]) return ACTION_CATEGORIES[action]
  const prefix = action.split(".")[0]
  if (RESOURCE_CATEGORIES[prefix]) return RESOURCE_CATEGORIES[prefix]
  if (action.startsWith("user_")) return "Instituição e Equipe"
  if (action.startsWith("doc_") || action === "approve" || action === "return")
    return "Documento"
  return "Outros"
}

/** Filtro por ação (`action`), agrupado pelas categorias da tela. */
export const AUDIT_ACTION_GROUPS: AuditFilterGroup[] = ACTION_GROUP_ORDER.map(
  (category) => ({
    category,
    options: Object.entries(ACTION_LABELS)
      .filter(([action]) => categoryOfAction(action) === category)
      .map(([value, label]) => ({ value, label })),
  }),
).filter((group) => group.options.length > 0)

export function auditActionLabel(action: string): string {
  return ACTION_LABELS[action] ?? LEGACY_ACTION_LABELS[action] ?? action
}

export function auditCategoryOf(
  action: string,
  resourceType: string,
): AuditScreenCategory {
  return (
    ACTION_CATEGORIES[action] ??
    RESOURCE_CATEGORIES[resourceType.toLowerCase()] ??
    categoryOfAction(action)
  )
}

const DETAIL_LABELS: Record<string, string> = {
  version: "versão",
  transcript_version: "versão da transcrição",
  email: "e-mail",
  role: "perfil",
  enabled: "ativado",
  allow_author_self_approval: "autor pode aprovar",
  justification: "justificativa",
  provider: "provedor",
  changes: "alterações",
  reason: "motivo",
  refresh_token_revoked: "sessão revogada",
  filename: "arquivo",
  content_type: "tipo",
  size_bytes: "tamanho",
  format: "formato",
  retention_days: "prazo de retenção (dias)",
  transcripts_removed: "transcrições removidas",
  request_type: "solicitação",
  already_anonymized: "já anonimizado",
  media_shares_removed: "compartilhamentos removidos",
}

/** Chaves de `details` que são caminhos internos do storage, não informação para o usuário. */
const HIDDEN_DETAIL_KEYS = new Set(["storage_key", "storage_bucket"])

const ROLE_LABELS: Record<string, string> = {
  ADMIN: "Administrador",
  EMPLOYEE: "Funcionário",
}

/** Motivos gravados em `auth.login_failed` e `media.expired`. */
const LOGIN_FAILURE_REASONS: Record<string, string> = {
  invalid_credentials: "credenciais inválidas",
  inactive_user: "usuário inativo",
  retention_policy: "política de retenção",
}

const DATA_SUBJECT_REQUEST_TYPES: Record<string, string> = {
  EXPORT: "exportação",
  DELETE: "exclusão",
}

function formatBytes(bytes: number): string {
  const units = ["B", "KB", "MB", "GB"]
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  const digits = unit === 0 ? 0 : 1
  return `${value.toFixed(digits).replace(".", ",")} ${units[unit]}`
}

function formatDetailValue(key: string, value: unknown): string | null {
  if (value === null || value === undefined || value === "") return null
  if (typeof value === "boolean") return value ? "sim" : "não"
  if (typeof value === "number") {
    return key === "size_bytes" ? formatBytes(value) : String(value)
  }
  if (typeof value === "string") {
    if (key === "role") return ROLE_LABELS[value] ?? value
    if (key === "reason") return LOGIN_FAILURE_REASONS[value] ?? value
    if (key === "request_type")
      return DATA_SUBJECT_REQUEST_TYPES[value] ?? value
    if (key === "format") return value.toUpperCase()
    return value
  }
  if (Array.isArray(value)) return value.length ? `${value.length} itens` : null
  if (typeof value === "object") {
    const keys = Object.keys(value as Record<string, unknown>)
    return keys.length ? keys.join(", ") : null
  }
  return null
}

/** Resume `details` (JSON livre) em texto legível; ids internos ficam de fora. */
export function describeAuditDetails(
  details: Record<string, unknown> | undefined,
): string {
  const parts: string[] = []
  for (const [key, value] of Object.entries(details ?? {})) {
    if (key === "id" || key.endsWith("_id") || HIDDEN_DETAIL_KEYS.has(key))
      continue
    const formatted = formatDetailValue(key, value)
    if (formatted === null) continue
    parts.push(`${DETAIL_LABELS[key] ?? key.replace(/_/g, " ")}: ${formatted}`)
  }
  return parts.length ? parts.join(" · ") : "—"
}

export function mapApiAuditLog(log: AuditLogItemResponse): ApiAuditEntry {
  return {
    id: log.id,
    userId: log.user_id ?? null,
    action: log.action,
    actionLabel: auditActionLabel(log.action),
    category: auditCategoryOf(log.action, log.resource_type),
    detail: describeAuditDetails(log.details),
    date: log.created_at,
  }
}

const DAY_MS = 86_400_000

/** Início do período em ISO 8601 (`start_date`); `undefined` para todo o período. */
export function periodStartDate(
  period: AuditPeriod,
  now: Date = new Date(),
): string | undefined {
  if (period === "Todo o período") return undefined
  if (period === "Hoje") {
    const startOfDay = new Date(now)
    startOfDay.setHours(0, 0, 0, 0)
    return startOfDay.toISOString()
  }
  const days = period === "Últimos 7 dias" ? 7 : 30
  return new Date(now.getTime() - days * DAY_MS).toISOString()
}

export function buildAuditQuery(
  filters: ApiAuditFilters,
  page: number,
  now: Date = new Date(),
): AuditListQuery {
  return {
    page,
    page_size: AUDIT_PAGE_SIZE,
    action: filters.action || undefined,
    resource_type: filters.resourceType || undefined,
    user_id: filters.userId || undefined,
    start_date: periodStartDate(filters.period, now),
  }
}

/** A instituição vem do token do administrador logado (sem `X-Institution-ID`). */
export async function fetchApiAuditPage(
  filters: ApiAuditFilters,
  page: number,
): Promise<ApiAuditPage> {
  const response = await docflowTypedApi.audit.listAuditLogs(
    buildAuditQuery(filters, page),
  )
  return {
    items: response.items.map(mapApiAuditLog),
    total: response.total,
    page: response.page,
    totalPages: response.total_pages,
  }
}

/** Usuários da instituição para o filtro e para exibir o nome do autor do evento. */
export async function fetchApiAuditUsers(): Promise<AuditUserOption[]> {
  const response = await docflowTypedApi.users.listUsers({
    page_size: AUDIT_USERS_PAGE_SIZE,
    sort_by: "name",
    sort_order: "asc",
  })
  return response.items.map((user) => ({ id: user.id, name: user.name }))
}
