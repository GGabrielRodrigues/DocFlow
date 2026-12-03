import type {
  AIProcessingConsentResponse,
  AIProcessingConsentUpdate,
  AuditLogItemResponse,
  CompleteDocumentFieldRequest,
  CompleteUploadRequest,
  CompressionRequest,
  CreateJobRequest,
  CreateTemplateRequest,
  CreateUserRequest,
  DashboardSummaryResponse,
  DataSubjectRequestCreate,
  DataSubjectRequestResponse,
  DocumentApprovalPolicyResponse,
  DocumentApprovalPolicyUpdate,
  DocumentCreateRequest,
  DocumentDetail,
  DocumentDiffResponse,
  DocumentExportRequest,
  DocumentExportResponse,
  DocumentGenerationRequest,
  DocumentListResponse,
  DocumentPatchRequest,
  DocumentRestoreRequest,
  DocumentReturnRequest,
  DocumentReviewRequest,
  DocumentReviewResponse,
  DocumentStateChangeRequest,
  DocumentVersionListResponse,
  DocumentVersionResponse,
  ForgotPasswordRequest,
  InstitutionDetailResponse,
  InstitutionProfileUpdate,
  JobListResponse,
  JobResponse,
  LivenessResponse,
  LoginRequest,
  LogoutRequest,
  MeResponse,
  MediaDetailResponse,
  MediaListResponse,
  MediaShareRequest,
  MediaShareResponse,
  MergeSpeakersRequest,
  MessageResponse,
  PaginatedAuditLogsResponse,
  PaginatedTranscriptsResponse,
  PaginatedUsersResponse,
  PresignPartsRequest,
  PresignPartsResponse,
  ReadinessResponse,
  RefreshRequest,
  RegistrationRequest,
  RegistrationResponse,
  RenameSpeakerRequest,
  ResetPasswordRequest,
  SearchResponse,
  SectionRegenerationRequest,
  SegmentEditRequest,
  SegmentResponse,
  SpeakerResponse,
  TemplateDetail,
  TemplateListResponse,
  TemplateMetadataPatch,
  TemplateVersionInput,
  TemplateVersionListResponse,
  TemplateVersionResponse,
  TokenResponse,
  TranscriptEditsResponse,
  TranscriptResponse,
  TranscriptSegmentsResponse,
  TranscriptionRequest,
  UpdateUserRequest,
  UploadInitRequest,
  UploadInitResponse,
  UploadStatusResponse,
  UserResponse,
  operations,
  paths,
} from "./api-schema.gen"
import { type HttpRequestOptions, httpRequest } from "./http-client"

export type ApiPath = keyof paths

export type HttpMethod = "get" | "post" | "put" | "patch" | "delete"

export type PathMethods<P extends ApiPath> = Extract<keyof paths[P], HttpMethod>

export type OperationFor<P extends ApiPath,
M extends PathMethods<P>,> = paths[P][M]

export type ExtractJsonSuccess<Op,> = Op extends {
  responses: infer R
}
  ? "200" extends keyof R
  ? R["200"] extends { content: { "application/json": infer T200 } }
  ? T200
  : void
  : "201" extends keyof R
    ? R["201"] extends { content: { "application/json": infer T201 } }
    ? T201
    : void
    : "202" extends keyof R
      ? R["202"] extends { content: { "application/json": infer T202 } }
      ? T202
      : void
      : void
  : void

export type ExtractRequestBody<Op,> = Op extends {
  requestBody: { content: { "application/json": infer B } }
}
  ? B
  : Op extends {
        requestBody?: { content: { "application/json": infer BOpt } }
      }
    ? BOpt | undefined
    : undefined

export interface TypedRequestInit<Op> {
  pathParams?: Op extends { parameters: { path: infer P } }
    ? P
    : Record<string, string | number>
  query?: Op extends { parameters: { query?: infer Q } }
    ? Q
    : Record<string, string | number | boolean | null | undefined>
  headers?: Record<string, string>
  body?: ExtractRequestBody<Op>
  signal?: AbortSignal
}

function interpolatePath(
  template: string,
  pathParams?: Record<string, unknown>,
): string {
  if (!pathParams) return template
  return template.replace(/\{([^}]+)\}/g, (_, key: string) => {
    const val = pathParams[key]
    if (val === undefined || val === null) {
      throw new Error(`Parâmetro de rota obrigatório ausente: {${key}}`)
    }
    return encodeURIComponent(String(val))
  })
}

function normalizeQueryParams(
  query?: Record<string, unknown>,
): Record<string, string | number | boolean | undefined> | undefined {
  if (!query) return undefined
  const cleaned: Record<string, string | number | boolean | undefined> = {}
  for (const [key, value] of Object.entries(query)) {
    if (value !== undefined && value !== null) {
      cleaned[key] = (value as string | number | boolean)
    }
  }
  return cleaned
}

/**
 * Executa uma chamada HTTP tipada garantida pelo contrato `contracts/openapi.json` (FE-03).
 */
export async function openapiRequest<P extends ApiPath,
M extends PathMethods<P>,>(
  path: P,
  method: M,
  init: TypedRequestInit<OperationFor<P, M>> = {},
): Promise<ExtractJsonSuccess<OperationFor<P, M>>> {
  const resolvedPath = interpolatePath(
    path,
    init.pathParams as Record<string, unknown> | undefined,
  )
  const options: HttpRequestOptions = {
    method: method.toUpperCase(),
    params: normalizeQueryParams(
      init.query as Record<string, unknown> | undefined,
    ),
    headers: init.headers,
    body: init.body,
    signal: init.signal,
  }
  return httpRequest<ExtractJsonSuccess<OperationFor<P, M>>>(
    resolvedPath,
    options,
  )
}

export type AuditListQuery = NonNullable<operations["list_audit_logs_api_v1_audit_get"]["parameters"]["query"]>

export type MediaListQuery = NonNullable<operations["list_media_api_v1_media_get"]["parameters"]["query"]>

export type JobListQuery = NonNullable<operations["list_jobs_api_v1_jobs_get"]["parameters"]["query"]>

export type TemplateListQuery = NonNullable<operations["list_templates_api_v1_templates_get"]["parameters"]["query"]>

export type TemplateVersionListQuery = NonNullable<operations["list_versions_api_v1_templates__template_id__versions_get"]["parameters"]["query"]>

export type TranscriptListQuery = NonNullable<operations["list_transcripts_api_v1_transcripts_get"]["parameters"]["query"]>

export type TranscriptSegmentsQuery = NonNullable<operations["list_segments_api_v1_transcripts__transcript_id__segments_get"]["parameters"]["query"]>

export type TranscriptExportFormat = "txt" | "docx" | "srt" | "vtt"

export type SearchQuery = NonNullable<operations["search_api_v1_search_get"]["parameters"]["query"]>

export type UserListQuery = NonNullable<operations["list_users_api_v1_users_get"]["parameters"]["query"]>

export type DocumentListQuery = NonNullable<operations["list_documents_api_v1_documents_get"]["parameters"]["query"]>

export type DocumentVersionListQuery = NonNullable<operations["list_document_versions_api_v1_documents__document_id__versions_get"]["parameters"]["query"]>

export type DocumentDiffQuery = NonNullable<operations["diff_document_versions_api_v1_documents__document_id__diff_get"]["parameters"]["query"]>

/**
 * Cliente de API de alto nível tipado a partir do esquema OpenAPI (`contracts/openapi.json`).
 */
export const docflowTypedApi = {
  health: {
    checkLiveness: (): Promise<LivenessResponse> =>
      openapiRequest("/health", "get"),
    checkReadiness: (): Promise<ReadinessResponse> =>
      openapiRequest("/ready", "get"),
  },
  identity: {
    registerInstitution: (
      body: RegistrationRequest,
    ): Promise<RegistrationResponse> =>
      openapiRequest("/api/v1/institutions/register", "post", { body }),
    getInstitution: (): Promise<InstitutionDetailResponse> =>
      openapiRequest("/api/v1/institution", "get"),
    updateInstitution: (
      body: InstitutionProfileUpdate,
    ): Promise<InstitutionDetailResponse> =>
      openapiRequest("/api/v1/institution", "patch", { body }),
    getDocumentApprovalPolicy: (): Promise<DocumentApprovalPolicyResponse> =>
      openapiRequest("/api/v1/institutions/document-approval-policy", "get"),
    updateDocumentApprovalPolicy: (
      body: DocumentApprovalPolicyUpdate,
    ): Promise<DocumentApprovalPolicyResponse> =>
      openapiRequest("/api/v1/institutions/document-approval-policy", "patch", {
        body,
      }),
    updateAiProcessingConsent: (
      body: AIProcessingConsentUpdate,
    ): Promise<AIProcessingConsentResponse> =>
      openapiRequest("/api/v1/institutions/ai-processing-consent", "patch", {
        body,
      }),
  },
  auth: {
    login: (body: LoginRequest): Promise<TokenResponse> =>
      openapiRequest("/api/v1/auth/login", "post", { body }),
    refresh: (body: RefreshRequest): Promise<TokenResponse> =>
      openapiRequest("/api/v1/auth/refresh", "post", { body }),
    logout: (body?: LogoutRequest | null): Promise<void> =>
      openapiRequest("/api/v1/auth/logout", "post", { body }),
    forgotPassword: (body: ForgotPasswordRequest): Promise<MessageResponse> =>
      openapiRequest("/api/v1/auth/forgot-password", "post", { body }),
    resetPassword: (body: ResetPasswordRequest): Promise<MessageResponse> =>
      openapiRequest("/api/v1/auth/reset-password", "post", { body }),
    getMe: (): Promise<MeResponse> => openapiRequest("/api/v1/auth/me", "get"),
  },
  media: {
    initUpload: (body: UploadInitRequest): Promise<UploadInitResponse> =>
      openapiRequest("/api/v1/media/uploads/init", "post", { body }),
    presignParts: (
      mediaId: string,
      body: PresignPartsRequest,
    ): Promise<PresignPartsResponse> =>
      openapiRequest("/api/v1/media/{media_id}/uploads/presign-parts", "post", {
        pathParams: { media_id: mediaId },
        body,
      }),
    completeUpload: (
      mediaId: string,
      body: CompleteUploadRequest,
    ): Promise<UploadStatusResponse> =>
      openapiRequest("/api/v1/media/{media_id}/uploads/complete", "post", {
        pathParams: { media_id: mediaId },
        body,
      }),
    abortUpload: (mediaId: string): Promise<void> =>
      openapiRequest("/api/v1/media/{media_id}/uploads/abort", "post", {
        pathParams: { media_id: mediaId },
      }),
    listMedia: (query?: MediaListQuery): Promise<MediaListResponse> =>
      openapiRequest("/api/v1/media", "get", { query }),
    getMedia: (mediaId: string): Promise<MediaDetailResponse> =>
      openapiRequest("/api/v1/media/{media_id}", "get", {
        pathParams: { media_id: mediaId },
      }),
    deleteMedia: (mediaId: string): Promise<void> =>
      openapiRequest("/api/v1/media/{media_id}", "delete", {
        pathParams: { media_id: mediaId },
      }),
    /** Compressão de vídeo (BE-27): a saída é sempre uma nova mídia (RN-18). */
    requestCompression: (
      mediaId: string,
      body: CompressionRequest,
      idempotencyKey?: string,
    ): Promise<JobResponse> =>
      openapiRequest("/api/v1/media/{media_id}/compress", "post", {
        pathParams: { media_id: mediaId },
        body,
        headers: idempotencyKey
          ? { "Idempotency-Key": idempotencyKey }
          : undefined,
      }),
    shareMedia: (
      mediaId: string,
      body: MediaShareRequest,
    ): Promise<MediaShareResponse> =>
      openapiRequest("/api/v1/media/{media_id}/shares", "post", {
        pathParams: { media_id: mediaId },
        body,
      }),
    unshareMedia: (mediaId: string, userId: string): Promise<void> =>
      openapiRequest("/api/v1/media/{media_id}/shares/{user_id}", "delete", {
        pathParams: { media_id: mediaId, user_id: userId },
      }),
  },
  templates: {
    listTemplates: (query?: TemplateListQuery): Promise<TemplateListResponse> =>
      openapiRequest("/api/v1/templates", "get", { query }),
    createTemplate: (body: CreateTemplateRequest): Promise<TemplateDetail> =>
      openapiRequest("/api/v1/templates", "post", { body }),
    getTemplate: (templateId: string): Promise<TemplateDetail> =>
      openapiRequest("/api/v1/templates/{template_id}", "get", {
        pathParams: { template_id: templateId },
      }),
    updateTemplate: (
      templateId: string,
      body: TemplateMetadataPatch,
    ): Promise<TemplateDetail> =>
      openapiRequest("/api/v1/templates/{template_id}", "patch", {
        pathParams: { template_id: templateId },
        body,
      }),
    /** Exclusão lógica: a API desativa o modelo e preserva as versões. */
    deactivateTemplate: (templateId: string): Promise<void> =>
      openapiRequest("/api/v1/templates/{template_id}", "delete", {
        pathParams: { template_id: templateId },
      }),
    listVersions: (
      templateId: string,
      query?: TemplateVersionListQuery,
    ): Promise<TemplateVersionListResponse> =>
      openapiRequest("/api/v1/templates/{template_id}/versions", "get", {
        pathParams: { template_id: templateId },
        query,
      }),
    publishVersion: (
      templateId: string,
      body: TemplateVersionInput,
    ): Promise<TemplateVersionResponse> =>
      openapiRequest("/api/v1/templates/{template_id}/versions", "post", {
        pathParams: { template_id: templateId },
        body,
      }),
    getVersion: (
      templateId: string,
      versionNumber: number,
    ): Promise<TemplateVersionResponse> =>
      openapiRequest(
        "/api/v1/templates/{template_id}/versions/{version_number}",
        "get",
        {
          pathParams: {
            template_id: templateId,
            version_number: versionNumber,
          },
        },
      ),
  },
  jobs: {
    listJobs: (query?: JobListQuery): Promise<JobListResponse> =>
      openapiRequest("/api/v1/jobs", "get", { query }),
    createJob: (
      body: CreateJobRequest,
      idempotencyKey?: string,
    ): Promise<JobResponse> =>
      openapiRequest("/api/v1/jobs", "post", {
        body,
        headers: idempotencyKey
          ? { "Idempotency-Key": idempotencyKey }
          : undefined,
      }),
    getJob: (jobId: string): Promise<JobResponse> =>
      openapiRequest("/api/v1/jobs/{job_id}", "get", {
        pathParams: { job_id: jobId },
      }),
    cancelJob: (jobId: string): Promise<JobResponse> =>
      openapiRequest("/api/v1/jobs/{job_id}/cancel", "post", {
        pathParams: { job_id: jobId },
      }),
    retryJob: (jobId: string): Promise<JobResponse> =>
      openapiRequest("/api/v1/jobs/{job_id}/retry", "post", {
        pathParams: { job_id: jobId },
      }),
    reprocessJob: (jobId: string): Promise<JobResponse> =>
      openapiRequest("/api/v1/jobs/{job_id}/reprocess", "post", {
        pathParams: { job_id: jobId },
      }),
  },
  transcripts: {
    requestTranscription: (
      mediaId: string,
      body: TranscriptionRequest,
      idempotencyKey?: string,
    ): Promise<JobResponse> =>
      openapiRequest("/api/v1/media/{media_id}/transcribe", "post", {
        pathParams: { media_id: mediaId },
        body,
        headers: idempotencyKey
          ? { "Idempotency-Key": idempotencyKey }
          : undefined,
      }),
    listTranscripts: (
      query?: TranscriptListQuery,
    ): Promise<PaginatedTranscriptsResponse> =>
      openapiRequest("/api/v1/transcripts", "get", { query }),
    getTranscript: (transcriptId: string): Promise<TranscriptResponse> =>
      openapiRequest("/api/v1/transcripts/{transcript_id}", "get", {
        pathParams: { transcript_id: transcriptId },
      }),
    listSegments: (
      transcriptId: string,
      query?: TranscriptSegmentsQuery,
    ): Promise<TranscriptSegmentsResponse> =>
      openapiRequest("/api/v1/transcripts/{transcript_id}/segments", "get", {
        pathParams: { transcript_id: transcriptId },
        query,
      }),
    updateSegment: (
      transcriptId: string,
      segmentId: string,
      body: SegmentEditRequest,
    ): Promise<SegmentResponse> =>
      openapiRequest(
        "/api/v1/transcripts/{transcript_id}/segments/{segment_id}",
        "patch",
        {
          pathParams: { transcript_id: transcriptId, segment_id: segmentId },
          body,
        },
      ),
    renameSpeaker: (
      transcriptId: string,
      speakerId: string,
      body: RenameSpeakerRequest,
    ): Promise<SpeakerResponse> =>
      openapiRequest(
        "/api/v1/transcripts/{transcript_id}/speakers/{speaker_id}",
        "patch",
        {
          pathParams: { transcript_id: transcriptId, speaker_id: speakerId },
          body,
        },
      ),
    mergeSpeakers: (
      transcriptId: string,
      speakerId: string,
      body: MergeSpeakersRequest,
    ): Promise<SpeakerResponse> =>
      openapiRequest(
        "/api/v1/transcripts/{transcript_id}/speakers/{speaker_id}/merge",
        "post",
        {
          pathParams: { transcript_id: transcriptId, speaker_id: speakerId },
          body,
        },
      ),
    listEdits: (transcriptId: string): Promise<TranscriptEditsResponse> =>
      openapiRequest("/api/v1/transcripts/{transcript_id}/edits", "get", {
        pathParams: { transcript_id: transcriptId },
      }),
    /** A exportação exige `Authorization`; por isso é baixada como blob. */
    exportTranscript: (
      transcriptId: string,
      format: TranscriptExportFormat,
    ): Promise<Blob> =>
      httpRequest<Blob>(
        `/api/v1/transcripts/${encodeURIComponent(transcriptId)}/export`,
        { method: "GET", params: { format }, responseType: "blob" },
      ),
  },
  audit: {
    listAuditLogs: (
      query?: AuditListQuery,
    ): Promise<PaginatedAuditLogsResponse> =>
      openapiRequest("/api/v1/audit", "get", { query }),
    getAuditLog: (logId: string): Promise<AuditLogItemResponse> =>
      openapiRequest("/api/v1/audit/{log_id}", "get", {
        pathParams: { log_id: logId },
      }),
  },
  search: {
    search: (query: SearchQuery): Promise<SearchResponse> =>
      openapiRequest("/api/v1/search", "get", { query }),
  },
  dashboard: {
    getSummary: (): Promise<DashboardSummaryResponse> =>
      openapiRequest("/api/v1/dashboard/summary", "get"),
  },
  users: {
    listUsers: (query?: UserListQuery): Promise<PaginatedUsersResponse> =>
      openapiRequest("/api/v1/users", "get", { query }),
    createUser: (body: CreateUserRequest): Promise<UserResponse> =>
      openapiRequest("/api/v1/users", "post", { body }),
    updateUser: (
      userId: string,
      body: UpdateUserRequest,
    ): Promise<UserResponse> =>
      openapiRequest("/api/v1/users/{user_id}", "patch", {
        pathParams: { user_id: userId },
        body,
      }),
  },
  documents: {
    listDocuments: (query?: DocumentListQuery): Promise<DocumentListResponse> =>
      openapiRequest("/api/v1/documents", "get", { query }),
    createDocument: (body: DocumentCreateRequest): Promise<DocumentDetail> =>
      openapiRequest("/api/v1/documents", "post", { body }),
    generateDocument: (
      body: DocumentGenerationRequest,
      idempotencyKey?: string,
    ): Promise<JobResponse> =>
      openapiRequest("/api/v1/documents/generate", "post", {
        body,
        headers: idempotencyKey
          ? { "Idempotency-Key": idempotencyKey }
          : undefined,
      }),
    getDocument: (documentId: string): Promise<DocumentDetail> =>
      openapiRequest("/api/v1/documents/{document_id}", "get", {
        pathParams: { document_id: documentId },
      }),
    updateDocument: (
      documentId: string,
      body: DocumentPatchRequest,
    ): Promise<DocumentDetail> =>
      openapiRequest("/api/v1/documents/{document_id}", "patch", {
        pathParams: { document_id: documentId },
        body,
      }),
    completeField: (
      documentId: string,
      fieldKey: string,
      body: CompleteDocumentFieldRequest,
    ): Promise<DocumentDetail> =>
      openapiRequest(
        "/api/v1/documents/{document_id}/fields/{field_key}",
        "patch",
        {
          pathParams: { document_id: documentId, field_key: fieldKey },
          body,
        },
      ),
    submitForValidation: (
      documentId: string,
      body: DocumentStateChangeRequest,
    ): Promise<DocumentDetail> =>
      openapiRequest(
        "/api/v1/documents/{document_id}/submit-validation",
        "post",
        {
          pathParams: { document_id: documentId },
          body,
        },
      ),
    regenerateSection: (
      documentId: string,
      sectionKey: string,
      body: SectionRegenerationRequest,
    ): Promise<DocumentDetail> =>
      openapiRequest(
        "/api/v1/documents/{document_id}/sections/{section_key}/regenerate",
        "post",
        {
          pathParams: { document_id: documentId, section_key: sectionKey },
          body,
        },
      ),
    reviewDocument: (
      documentId: string,
      body: DocumentReviewRequest,
    ): Promise<DocumentReviewResponse> =>
      openapiRequest("/api/v1/documents/{document_id}/review", "post", {
        pathParams: { document_id: documentId },
        body,
      }),
    listVersions: (
      documentId: string,
      query?: DocumentVersionListQuery,
    ): Promise<DocumentVersionListResponse> =>
      openapiRequest("/api/v1/documents/{document_id}/versions", "get", {
        pathParams: { document_id: documentId },
        query,
      }),
    getVersion: (
      documentId: string,
      versionNumber: number,
    ): Promise<DocumentVersionResponse> =>
      openapiRequest(
        "/api/v1/documents/{document_id}/versions/{version_number}",
        "get",
        {
          pathParams: {
            document_id: documentId,
            version_number: versionNumber,
          },
        },
      ),
    diffVersions: (
      documentId: string,
      query: DocumentDiffQuery,
    ): Promise<DocumentDiffResponse> =>
      openapiRequest("/api/v1/documents/{document_id}/diff", "get", {
        pathParams: { document_id: documentId },
        query,
      }),
    restoreVersion: (
      documentId: string,
      body: DocumentRestoreRequest,
    ): Promise<DocumentDetail> =>
      openapiRequest("/api/v1/documents/{document_id}/restore", "post", {
        pathParams: { document_id: documentId },
        body,
      }),
    listPendingValidation: (
      query?: DocumentListQuery,
    ): Promise<DocumentListResponse> =>
      openapiRequest("/api/v1/documents/pending-validation", "get", { query }),
    approveDocument: (
      documentId: string,
      body: DocumentStateChangeRequest,
    ): Promise<DocumentDetail> =>
      openapiRequest("/api/v1/documents/{document_id}/approve", "post", {
        pathParams: { document_id: documentId },
        body,
      }),
    returnDocument: (
      documentId: string,
      body: DocumentReturnRequest,
    ): Promise<DocumentDetail> =>
      openapiRequest("/api/v1/documents/{document_id}/return", "post", {
        pathParams: { document_id: documentId },
        body,
      }),
    requestExport: (
      documentId: string,
      body: DocumentExportRequest,
    ): Promise<DocumentExportResponse> =>
      openapiRequest("/api/v1/documents/{document_id}/exports", "post", {
        pathParams: { document_id: documentId },
        body,
      }),
    getExportStatus: (
      documentId: string,
      jobId: string,
    ): Promise<DocumentExportResponse> =>
      openapiRequest(
        "/api/v1/documents/{document_id}/exports/{job_id}",
        "get",
        {
          pathParams: { document_id: documentId, job_id: jobId },
        },
      ),
  },
  lgpd: {
    createDataSubjectRequest: (
      body: DataSubjectRequestCreate,
    ): Promise<DataSubjectRequestResponse> =>
      openapiRequest("/api/v1/lgpd/data-subject-requests", "post", { body }),
  },
}
