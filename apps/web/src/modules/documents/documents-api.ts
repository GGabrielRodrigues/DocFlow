import { docflowTypedApi } from "@/lib/api-client"
import type {
  DocumentDetail,
  DocumentPatchRequest,
  JobResponse,
} from "@/lib/api-schema.gen"
import { ApiProblemError } from "@/lib/http-client"

/** Integração do assistente de geração de documentos com a API real (FE-12). */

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

export function describeDocumentApiError(error: unknown): string {
  if (error instanceof ApiProblemError) {
    const base = error.detail ?? error.message
    return error.requestId ? `${base} (código: ${error.requestId})` : base
  }
  if (error instanceof Error && error.message) return error.message
  return "Não foi possível concluir a operação no servidor."
}
