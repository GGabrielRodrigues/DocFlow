import type {
  AuditLogItemResponse,
  CompleteUploadRequest,
  CreateJobRequest,
  CreateUserRequest,
  ForgotPasswordRequest,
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
  MessageResponse,
  PaginatedAuditLogsResponse,
  PaginatedUsersResponse,
  PresignPartsRequest,
  PresignPartsResponse,
  ReadinessResponse,
  RecordAuditLogRequest,
  RefreshRequest,
  RegistrationRequest,
  RegistrationResponse,
  ResetPasswordRequest,
  TokenResponse,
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

export type OperationFor<
  P extends ApiPath,
  M extends PathMethods<P>,
> = paths[P][M]

export type ExtractJsonSuccess<Op> = Op extends {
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

export type ExtractRequestBody<Op> = Op extends {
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
      cleaned[key] = value as string | number | boolean
    }
  }
  return cleaned
}

/**
 * Executa uma chamada HTTP tipada garantida pelo contrato `contracts/openapi.json` (FE-03).
 */
export async function openapiRequest<
  P extends ApiPath,
  M extends PathMethods<P>,
>(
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

export type AuditListQuery = NonNullable<
  operations["list_audit_logs_api_v1_audit_get"]["parameters"]["query"]
>

export type MediaListQuery = NonNullable<
  operations["list_media_api_v1_media_get"]["parameters"]["query"]
>

export type JobListQuery = NonNullable<
  operations["list_jobs_api_v1_jobs_get"]["parameters"]["query"]
>

export type UserListQuery = NonNullable<
  operations["list_users_api_v1_users_get"]["parameters"]["query"]
>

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
    getMe: (): Promise<MeResponse> =>
      openapiRequest("/api/v1/auth/me", "get"),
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
  audit: {
    listAuditLogs: (
      query?: AuditListQuery,
    ): Promise<PaginatedAuditLogsResponse> =>
      openapiRequest("/api/v1/audit", "get", { query }),
    recordAuditLog: (
      body: RecordAuditLogRequest,
    ): Promise<AuditLogItemResponse> =>
      openapiRequest("/api/v1/audit", "post", { body }),
    getAuditLog: (logId: string): Promise<AuditLogItemResponse> =>
      openapiRequest("/api/v1/audit/{log_id}", "get", {
        pathParams: { log_id: logId },
      }),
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
}
