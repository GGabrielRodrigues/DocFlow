import { docflowTypedApi } from "@/lib/api-client"
import type {
  DocumentDetail,
  DocumentDiffResponse,
  DocumentExportResponse,
  DocumentListItem,
  DocumentPatchRequest,
  DocumentReviewResponse,
  DocumentStatus as ApiDocumentStatus,
  DocumentVersionListResponse,
  JobResponse,
} from "@/lib/api-schema.gen"
import { ApiProblemError } from "@/lib/http-client"
import type { DocumentItem, DocumentStatus } from "@/lib/types"

/** Integração de documentos (FE-12 / FE-13) com a API real. */

export const documentQueryKeys = {
  all: (userId: string) => ["api", "documents", userId] as const,
  list: (userId: string) => ["api", "documents", userId, "list"] as const,
  pendingValidation: (userId: string) =>
    ["api", "documents", userId, "pending-validation"] as const,
  detail: (userId: string, documentId: string) =>
    ["api", "documents", userId, "detail", documentId] as const,
  versions: (userId: string, documentId: string) =>
    ["api", "documents", userId, "versions", documentId] as const,
}

const API_STATUS_TO_UI: Record<ApiDocumentStatus, DocumentStatus> = {
  DRAFT: "Rascunho",
  IN_VALIDATION: "Em validação",
  APPROVED: "Aprovado",
  RETURNED: "Devolvido",
}

export function mapApiDocumentStatus(
  status: ApiDocumentStatus,
): DocumentStatus {
  return API_STATUS_TO_UI[status] ?? "Rascunho"
}

export function mapApiDocumentListItem(
  item: DocumentListItem,
  institutionId: string,
): DocumentItem {
  return {
    id: item.id,
    institutionId,
    title: item.title,
    type: "Ata",
    content: "",
    status: mapApiDocumentStatus(item.status),
    authorId: item.author_id,
    updatedAt: item.updated_at,
    templateVersion: item.current_version_number,
  }
}

export async function fetchApiDocuments(
  institutionId: string,
): Promise<DocumentItem[]> {
  const response = await docflowTypedApi.documents.listDocuments({
    page: 1,
    page_size: 100,
  })
  return response.items.map((item) =>
    mapApiDocumentListItem(item, institutionId),
  )
}

export interface GenerateDocumentInput {
  templateId: string
  transcriptIds: string[]
  extraContext?: string
  idempotencyKey?: string
}

export function requestDocumentGeneration(
  input: GenerateDocumentInput,
): Promise<JobResponse> {
  const extra = input.extraContext?.trim()
  return docflowTypedApi.documents.generateDocument(
    {
      template_id: input.templateId,
      transcript_ids: input.transcriptIds,
      extra_context: extra ? extra : null,
    },
    input.idempotencyKey ?? crypto.randomUUID(),
  )
}

export function fetchGenerationJob(jobId: string): Promise<JobResponse> {
  return docflowTypedApi.jobs.getJob(jobId)
}

export function cancelGenerationJob(jobId: string): Promise<JobResponse> {
  return docflowTypedApi.jobs.cancelJob(jobId)
}

export function fetchApiDocument(documentId: string): Promise<DocumentDetail> {
  return docflowTypedApi.documents.getDocument(documentId)
}

export function completeApiDocumentField(
  documentId: string,
  fieldKey: string,
  expectedVersionNumber: number,
  value: string | string[],
): Promise<DocumentDetail> {
  return docflowTypedApi.documents.completeField(documentId, fieldKey, {
    expected_version_number: expectedVersionNumber,
    value,
  })
}

export function updateApiDocument(
  documentId: string,
  body: DocumentPatchRequest,
): Promise<DocumentDetail> {
  return docflowTypedApi.documents.updateDocument(documentId, body)
}

export function submitApiDocumentForValidation(
  documentId: string,
  expectedVersionNumber: number,
): Promise<DocumentDetail> {
  return docflowTypedApi.documents.submitForValidation(documentId, {
    expected_version_number: expectedVersionNumber,
  })
}

export function regenerateApiDocumentSection(
  documentId: string,
  sectionKey: string,
  expectedVersionNumber: number,
  instruction?: string,
): Promise<DocumentDetail> {
  const trimmed = instruction?.trim()
  return docflowTypedApi.documents.regenerateSection(documentId, sectionKey, {
    expected_version_number: expectedVersionNumber,
    instruction: trimmed ? trimmed : null,
  })
}

export function reviewApiDocument(
  documentId: string,
  expectedVersionNumber: number,
): Promise<DocumentReviewResponse> {
  return docflowTypedApi.documents.reviewDocument(documentId, {
    expected_version_number: expectedVersionNumber,
  })
}

export function fetchApiDocumentVersions(
  documentId: string,
): Promise<DocumentVersionListResponse> {
  return docflowTypedApi.documents.listVersions(documentId, {
    page: 1,
    page_size: 100,
  })
}

export function diffApiDocumentVersions(
  documentId: string,
  fromVersion: number,
  toVersion: number,
): Promise<DocumentDiffResponse> {
  return docflowTypedApi.documents.diffVersions(documentId, {
    from_version: fromVersion,
    to_version: toVersion,
  })
}

export function restoreApiDocumentVersion(
  documentId: string,
  sourceVersionNumber: number,
  expectedVersionNumber: number,
  changeNote?: string,
): Promise<DocumentDetail> {
  const trimmed = changeNote?.trim()
  return docflowTypedApi.documents.restoreVersion(documentId, {
    source_version_number: sourceVersionNumber,
    expected_version_number: expectedVersionNumber,
    change_note: trimmed ? trimmed : null,
  })
}

export async function fetchApiPendingValidationDocuments(
  institutionId: string,
): Promise<DocumentItem[]> {
  const response = await docflowTypedApi.documents.listPendingValidation({
    page: 1,
    page_size: 100,
  })
  return response.items.map((item) =>
    mapApiDocumentListItem(item, institutionId),
  )
}

export function approveApiDocument(
  documentId: string,
  expectedVersionNumber: number,
): Promise<DocumentDetail> {
  return docflowTypedApi.documents.approveDocument(documentId, {
    expected_version_number: expectedVersionNumber,
  })
}

export function returnApiDocument(
  documentId: string,
  expectedVersionNumber: number,
  justification: string,
): Promise<DocumentDetail> {
  return docflowTypedApi.documents.returnDocument(documentId, {
    expected_version_number: expectedVersionNumber,
    justification: justification.trim(),
  })
}

export type DocumentExportFormat = "DOCX" | "PDF"

export function requestApiDocumentExport(
  documentId: string,
  expectedVersionNumber: number,
  format: DocumentExportFormat,
): Promise<DocumentExportResponse> {
  return docflowTypedApi.documents.requestExport(documentId, {
    expected_version_number: expectedVersionNumber,
    format,
  })
}

export function fetchApiDocumentExportStatus(
  documentId: string,
  jobId: string,
): Promise<DocumentExportResponse> {
  return docflowTypedApi.documents.getExportStatus(documentId, jobId)
}

/**
 * 503 em uma mudança de estado: o servidor salvou a alteração, mas não conseguiu
 * enviar a notificação por e-mail. A operação deve ser tratada como concluída.
 */
export function isSavedButNotificationFailed(error: unknown): boolean {
  return error instanceof ApiProblemError && error.status === 503
}

export const NOTIFICATION_FAILED_WARNING =
  "A notificação por e-mail não pôde ser enviada; avise os validadores."

export function describeDocumentApiError(error: unknown): string {
  if (error instanceof ApiProblemError) {
    const base = error.detail ?? error.message
    return error.requestId ? `${base} (código: ${error.requestId})` : base
  }
  if (error instanceof Error && error.message) return error.message
  return "Não foi possível concluir a operação no servidor."
}
