// Este arquivo é gerado automaticamente a partir de contracts/openapi.json (FE-03).
// Não edite manualmente. Execute `pnpm --dir apps/web run generate:api` para atualizar.

export interface components {
  schemas: {
    AdministratorRegistrationData: {
      name: string
      email: string
      password: string
    }
    AdministratorResponse: {
      id: string
      institution_id: string
      name: string
      email: string
      role: string
      status: string
    }
    AuditLogItemResponse: {
      id: string
      institution_id: string
      user_id?: string | null
      action: string
      resource_type: string
      resource_id?: string | null
      details?: Record<string, unknown>
      ip_address?: string | null
      created_at: string
    }
    CompleteUploadRequest: {
      parts: Record<string, unknown>[]
    }
    CreateJobRequest: {
      type: components["schemas"]["JobType"]
      media_id: string
    }
    ForgotPasswordRequest: {
      email: string
    }
    HTTPValidationError: {
      detail?: components["schemas"]["ValidationError"][]
    }
    InstitutionMeResponse: {
      id: string
      name: string
      institution_type: string
      cnpj: string
      email: string
      phone?: string | null
      address?: string | null
      created_at: string
    }
    InstitutionRegistrationData: {
      name: string
      institution_type: string
      cnpj: string
      email: string
      phone?: string | null
      address?: string | null
    }
    InstitutionResponse: {
      id: string
      name: string
      institution_type: string
      cnpj: string
      email: string
      phone: string | null
      address: string | null
    }
    JobListResponse: {
      items: components["schemas"]["JobResponse"][]
      total: number
    }
    JobResponse: {
      id: string
      institution_id: string
      type: components["schemas"]["JobType"]
      state: components["schemas"]["JobState"]
      progress: number
      progress_percent: number
      error: string | null
      attempts: number
      resource_type: string
      resource_id: string
      celery_task_id: string | null
      created_at: string
      updated_at: string
    }
    JobState: "QUEUED" | "PROCESSING" | "COMPLETED" | "FAILED" | "CANCELED"
    JobType: "METADATA_EXTRACTION" | "VIDEO_COMPRESSION" | "TRANSCRIPTION" | "DOCUMENT_GENERATION" | "DOCUMENT_REVIEW" | "DOCUMENT_EXPORT"
    LivenessResponse: {
      status: string
      service: string
    }
    LoginRequest: {
      email: string
      password: string
    }
    LogoutRequest: {
      refresh_token?: string | null
    }
    MeResponse: {
      user: components["schemas"]["UserMeResponse"]
      institution: components["schemas"]["InstitutionMeResponse"]
    }
    MediaDetailResponse: {
      id: string
      institution_id: string
      author_id?: string | null
      original_filename: string
      content_type: string
      size_bytes: number
      declared_duration_seconds: number
      status: string
      preview_url: string
      download_url: string
      expires_in: number
    }
    MediaListResponse: {
      items: components["schemas"]["MediaResponse"][]
      total: number
    }
    MediaResponse: {
      id: string
      institution_id: string
      author_id?: string | null
      original_filename: string
      content_type: string
      size_bytes: number
      declared_duration_seconds: number
      status: string
    }
    MediaShareRequest: {
      user_id: string
    }
    MediaShareResponse: {
      media_id: string
      user_id: string
    }
    MessageResponse: {
      message: string
    }
    PaginatedAuditLogsResponse: {
      items: components["schemas"]["AuditLogItemResponse"][]
      total: number
      page: number
      page_size: number
      total_pages: number
    }
    PresignPartsRequest: {
      part_numbers: number[]
    }
    PresignPartsResponse: {
      parts: Record<string, unknown>[]
    }
    ReadinessResponse: {
      status: string
      checks: Record<string, string>
      request_id: string
    }
    RecordAuditLogRequest: {
      action: string
      resource_type: string
      user_id?: string | null
      resource_id?: string | null
      details?: Record<string, unknown>
      ip_address?: string | null
    }
    RefreshRequest: {
      refresh_token: string
    }
    RegistrationRequest: {
      institution: components["schemas"]["InstitutionRegistrationData"]
      administrator: components["schemas"]["AdministratorRegistrationData"]
    }
    RegistrationResponse: {
      institution: components["schemas"]["InstitutionResponse"]
      administrator: components["schemas"]["AdministratorResponse"]
    }
    ResetPasswordRequest: {
      token: string
      new_password: string
    }
    TokenResponse: {
      access_token: string
      refresh_token: string
      token_type?: string
      expires_in?: number
    }
    UploadInitRequest: {
      filename: string
      content_type: string
      size_bytes: number
      duration_seconds: number
    }
    UploadInitResponse: {
      media_id: string
      upload_id: string
      part_size: number
      total_parts: number
      status: string
    }
    UploadStatusResponse: {
      media_id: string
      status: string
    }
    UserMeResponse: {
      id: string
      name: string
      email: string
      role: string
      status: string
      institution_id: string
      created_at: string
    }
    ValidationError: {
      loc: (string | number)[]
      msg: string
      type: string
      input?: unknown
      ctx?: Record<string, unknown>
    }
  }
}

export interface operations {
  health_health_get: {
    parameters?: never
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["LivenessResponse"]
        }
      }
    }
  }
  ready_ready_get: {
    parameters?: never
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["ReadinessResponse"]
        }
      }
    }
  }
  register_institution_api_v1_institutions_register_post: {
    parameters?: never
    requestBody: {
      content: {
        "application/json": components["schemas"]["RegistrationRequest"]
      }
    }
    responses: {
      "201": {
        content: {
          "application/json": components["schemas"]["RegistrationResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  init_upload_api_v1_media_uploads_init_post: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["UploadInitRequest"]
      }
    }
    responses: {
      "201": {
        content: {
          "application/json": components["schemas"]["UploadInitResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  presign_parts_api_v1_media__media_id__uploads_presign_parts_post: {
    parameters: {
      path: {
        media_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["PresignPartsRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["PresignPartsResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  complete_upload_api_v1_media__media_id__uploads_complete_post: {
    parameters: {
      path: {
        media_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["CompleteUploadRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["UploadStatusResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  list_media_api_v1_media_get: {
    parameters: {
      query?: {
        status_filter?: string | null
        content_type?: string | null
        search?: string | null
        limit?: number
        offset?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["MediaListResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  share_media_api_v1_media__media_id__shares_post: {
    parameters: {
      path: {
        media_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["MediaShareRequest"]
      }
    }
    responses: {
      "201": {
        content: {
          "application/json": components["schemas"]["MediaShareResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  unshare_media_api_v1_media__media_id__shares__user_id__delete: {
    parameters: {
      path: {
        media_id: string
        user_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "204": {
        content?: never
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_media_api_v1_media__media_id__get: {
    parameters: {
      path: {
        media_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["MediaDetailResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  delete_media_api_v1_media__media_id__delete: {
    parameters: {
      path: {
        media_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "204": {
        content?: never
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  abort_upload_api_v1_media__media_id__uploads_abort_post: {
    parameters: {
      path: {
        media_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "204": {
        content?: never
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  list_jobs_api_v1_jobs_get: {
    parameters: {
      query?: {
        state?: components["schemas"]["JobState"] | null
        job_type?: components["schemas"]["JobType"] | null
        media_id?: string | null
        limit?: number
        offset?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["JobListResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  create_job_api_v1_jobs_post: {
    parameters: {
      header?: {
        "Idempotency-Key"?: string | null
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateJobRequest"]
      }
    }
    responses: {
      "202": {
        content: {
          "application/json": components["schemas"]["JobResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_job_api_v1_jobs__job_id__get: {
    parameters: {
      path: {
        job_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["JobResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  cancel_job_api_v1_jobs__job_id__cancel_post: {
    parameters: {
      path: {
        job_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["JobResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  reprocess_job_api_v1_jobs__job_id__reprocess_post: {
    parameters: {
      path: {
        job_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["JobResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  retry_job_api_v1_jobs__job_id__retry_post: {
    parameters: {
      path: {
        job_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["JobResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  job_events_api_v1_jobs__job_id__events_get: {
    parameters: {
      path: {
        job_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": unknown
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  list_audit_logs_api_v1_audit_get: {
    parameters: {
      query?: {
        action?: string | null
        resource_type?: string | null
        user_id?: string | null
        start_date?: string | null
        end_date?: string | null
        page?: number
        page_size?: number
        institution_id?: string | null
      }
      header?: {
        "X-Institution-ID"?: string | null
        "X-Tenant-ID"?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["PaginatedAuditLogsResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  record_audit_log_api_v1_audit_post: {
    parameters: {
      header?: {
        "X-Institution-ID"?: string | null
        "X-Tenant-ID"?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["RecordAuditLogRequest"]
      }
    }
    responses: {
      "201": {
        content: {
          "application/json": components["schemas"]["AuditLogItemResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_audit_log_api_v1_audit__log_id__get: {
    parameters: {
      path: {
        log_id: string
      }
      header?: {
        "X-Institution-ID"?: string | null
        "X-Tenant-ID"?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["AuditLogItemResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  login_api_v1_auth_login_post: {
    parameters?: never
    requestBody: {
      content: {
        "application/json": components["schemas"]["LoginRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TokenResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  refresh_api_v1_auth_refresh_post: {
    parameters?: never
    requestBody: {
      content: {
        "application/json": components["schemas"]["RefreshRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TokenResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  logout_api_v1_auth_logout_post: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: {
      content: {
        "application/json": components["schemas"]["LogoutRequest"] | null
      }
    }
    responses: {
      "204": {
        content?: never
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  forgot_password_api_v1_auth_forgot_password_post: {
    parameters?: never
    requestBody: {
      content: {
        "application/json": components["schemas"]["ForgotPasswordRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["MessageResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  reset_password_api_v1_auth_reset_password_post: {
    parameters?: never
    requestBody: {
      content: {
        "application/json": components["schemas"]["ResetPasswordRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["MessageResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_me_api_v1_auth_me_get: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["MeResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
}

export interface paths {
  "/health": {
    get: operations["health_health_get"]
  }
  "/ready": {
    get: operations["ready_ready_get"]
  }
  "/api/v1/institutions/register": {
    post: operations["register_institution_api_v1_institutions_register_post"]
  }
  "/api/v1/media/uploads/init": {
    post: operations["init_upload_api_v1_media_uploads_init_post"]
  }
  "/api/v1/media/{media_id}/uploads/presign-parts": {
    post: operations["presign_parts_api_v1_media__media_id__uploads_presign_parts_post"]
  }
  "/api/v1/media/{media_id}/uploads/complete": {
    post: operations["complete_upload_api_v1_media__media_id__uploads_complete_post"]
  }
  "/api/v1/media": {
    get: operations["list_media_api_v1_media_get"]
  }
  "/api/v1/media/{media_id}/shares": {
    post: operations["share_media_api_v1_media__media_id__shares_post"]
  }
  "/api/v1/media/{media_id}/shares/{user_id}": {
    delete: operations["unshare_media_api_v1_media__media_id__shares__user_id__delete"]
  }
  "/api/v1/media/{media_id}": {
    get: operations["get_media_api_v1_media__media_id__get"]
    delete: operations["delete_media_api_v1_media__media_id__delete"]
  }
  "/api/v1/media/{media_id}/uploads/abort": {
    post: operations["abort_upload_api_v1_media__media_id__uploads_abort_post"]
  }
  "/api/v1/jobs": {
    get: operations["list_jobs_api_v1_jobs_get"]
    post: operations["create_job_api_v1_jobs_post"]
  }
  "/api/v1/jobs/{job_id}": {
    get: operations["get_job_api_v1_jobs__job_id__get"]
  }
  "/api/v1/jobs/{job_id}/cancel": {
    post: operations["cancel_job_api_v1_jobs__job_id__cancel_post"]
  }
  "/api/v1/jobs/{job_id}/reprocess": {
    post: operations["reprocess_job_api_v1_jobs__job_id__reprocess_post"]
  }
  "/api/v1/jobs/{job_id}/retry": {
    post: operations["retry_job_api_v1_jobs__job_id__retry_post"]
  }
  "/api/v1/jobs/{job_id}/events": {
    get: operations["job_events_api_v1_jobs__job_id__events_get"]
  }
  "/api/v1/audit": {
    get: operations["list_audit_logs_api_v1_audit_get"]
    post: operations["record_audit_log_api_v1_audit_post"]
  }
  "/api/v1/audit/{log_id}": {
    get: operations["get_audit_log_api_v1_audit__log_id__get"]
  }
  "/api/v1/auth/login": {
    post: operations["login_api_v1_auth_login_post"]
  }
  "/api/v1/auth/refresh": {
    post: operations["refresh_api_v1_auth_refresh_post"]
  }
  "/api/v1/auth/logout": {
    post: operations["logout_api_v1_auth_logout_post"]
  }
  "/api/v1/auth/forgot-password": {
    post: operations["forgot_password_api_v1_auth_forgot_password_post"]
  }
  "/api/v1/auth/reset-password": {
    post: operations["reset_password_api_v1_auth_reset_password_post"]
  }
  "/api/v1/auth/me": {
    get: operations["get_me_api_v1_auth_me_get"]
  }
}

export type AdministratorRegistrationData = components["schemas"]["AdministratorRegistrationData"]
export type AdministratorResponse = components["schemas"]["AdministratorResponse"]
export type AuditLogItemResponse = components["schemas"]["AuditLogItemResponse"]
export type CompleteUploadRequest = components["schemas"]["CompleteUploadRequest"]
export type CreateJobRequest = components["schemas"]["CreateJobRequest"]
export type ForgotPasswordRequest = components["schemas"]["ForgotPasswordRequest"]
export type HTTPValidationError = components["schemas"]["HTTPValidationError"]
export type InstitutionMeResponse = components["schemas"]["InstitutionMeResponse"]
export type InstitutionRegistrationData = components["schemas"]["InstitutionRegistrationData"]
export type InstitutionResponse = components["schemas"]["InstitutionResponse"]
export type JobListResponse = components["schemas"]["JobListResponse"]
export type JobResponse = components["schemas"]["JobResponse"]
export type JobState = components["schemas"]["JobState"]
export type JobType = components["schemas"]["JobType"]
export type LivenessResponse = components["schemas"]["LivenessResponse"]
export type LoginRequest = components["schemas"]["LoginRequest"]
export type LogoutRequest = components["schemas"]["LogoutRequest"]
export type MeResponse = components["schemas"]["MeResponse"]
export type MediaDetailResponse = components["schemas"]["MediaDetailResponse"]
export type MediaListResponse = components["schemas"]["MediaListResponse"]
export type MediaResponse = components["schemas"]["MediaResponse"]
export type MediaShareRequest = components["schemas"]["MediaShareRequest"]
export type MediaShareResponse = components["schemas"]["MediaShareResponse"]
export type MessageResponse = components["schemas"]["MessageResponse"]
export type PaginatedAuditLogsResponse = components["schemas"]["PaginatedAuditLogsResponse"]
export type PresignPartsRequest = components["schemas"]["PresignPartsRequest"]
export type PresignPartsResponse = components["schemas"]["PresignPartsResponse"]
export type ReadinessResponse = components["schemas"]["ReadinessResponse"]
export type RecordAuditLogRequest = components["schemas"]["RecordAuditLogRequest"]
export type RefreshRequest = components["schemas"]["RefreshRequest"]
export type RegistrationRequest = components["schemas"]["RegistrationRequest"]
export type RegistrationResponse = components["schemas"]["RegistrationResponse"]
export type ResetPasswordRequest = components["schemas"]["ResetPasswordRequest"]
export type TokenResponse = components["schemas"]["TokenResponse"]
export type UploadInitRequest = components["schemas"]["UploadInitRequest"]
export type UploadInitResponse = components["schemas"]["UploadInitResponse"]
export type UploadStatusResponse = components["schemas"]["UploadStatusResponse"]
export type UserMeResponse = components["schemas"]["UserMeResponse"]
export type ValidationError = components["schemas"]["ValidationError"]
