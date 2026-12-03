// Este arquivo é gerado automaticamente a partir de contracts/openapi.json (FE-03).
// Não edite manualmente. Execute `pnpm --dir apps/web run generate:api` para atualizar.

export interface components {
  schemas: {
    AIProcessingConsentResponse: {
      institution_id: string
      enabled: boolean
    }
    AIProcessingConsentUpdate: {
      enabled: boolean
    }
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
    CompleteDocumentFieldRequest: {
      expected_version_number: number
      value: unknown
    }
    CompleteUploadRequest: {
      parts: components["schemas"]["UploadPartRequest"][]
    }
    CompressionProfile: "LIGHT" | "HIGH_QUALITY" | "AUDIO_ONLY"
    CompressionRequest: {
      profile: components["schemas"]["CompressionProfile"]
    }
    CreateJobRequest: {
      type: components["schemas"]["JobType"]
      media_id: string
    }
    CreateTemplateRequest: {
      fields_schema: components["schemas"]["TemplateFieldDefinition"][]
      body_format: components["schemas"]["TemplateBodyFormat"]
      body_content?: string | null
      docx_base64?: string | null
      name: string
      category: string
      description?: string | null
    }
    CreateUserRequest: {
      name: string
      email: string
      role: string
    }
    DashboardActivity: {
      id: string
      action: string
      resource_type: string
      resource_id?: string | null
      user_id?: string | null
      user_name?: string | null
      details: Record<string, unknown>
      created_at: string
    }
    DashboardDocumentsByStatus: {
      DRAFT: number
      IN_VALIDATION: number
      APPROVED: number
      RETURNED: number
    }
    DashboardProcessingJob: {
      id: string
      type: string
      state: string
      progress_percent: number
      resource_type: string
      resource_id: string
      resource_name?: string | null
      created_at: string
    }
    DashboardSummaryResponse: {
      documents_by_status: components["schemas"]["DashboardDocumentsByStatus"]
      documents_total: number
      media_by_status: Record<string, number>
      media_total: number
      media_processing: number
      jobs_in_progress: number
      processing_jobs: components["schemas"]["DashboardProcessingJob"][]
      recent_activity: components["schemas"]["DashboardActivity"][]
      activity_scope: "institution" | "user"
    }
    DataSubjectErasure: {
      anonymized_at: string
      already_anonymized: boolean
      media_shares_removed: number
      retained: string[]
    }
    DataSubjectExport: {
      user: components["schemas"]["SubjectProfile"]
      media: components["schemas"]["SubjectMedia"][]
      shared_media_ids: string[]
      documents: components["schemas"]["SubjectDocument"][]
      document_versions: components["schemas"]["SubjectDocumentVersion"][]
      transcript_edits: components["schemas"]["SubjectTranscriptEdit"][]
      jobs: components["schemas"]["SubjectJob"][]
      templates: components["schemas"]["SubjectTemplate"][]
      audit_events: components["schemas"]["SubjectAuditEvent"][]
    }
    DataSubjectRequestCreate: {
      request_type: components["schemas"]["DataSubjectRequestType"]
      subject_user_id: string
    }
    DataSubjectRequestResponse: {
      request_type: components["schemas"]["DataSubjectRequestType"]
      subject_user_id: string
      processed_at: string
      export?: components["schemas"]["DataSubjectExport"] | null
      erasure?: components["schemas"]["DataSubjectErasure"] | null
    }
    DataSubjectRequestType: "EXPORT" | "DELETE"
    DocumentApprovalPolicyResponse: {
      institution_id: string
      allow_author_self_approval: boolean
    }
    DocumentApprovalPolicyUpdate: {
      allow_author_self_approval: boolean
    }
    DocumentCreateRequest: {
      title: string
      sections: Record<string, string>
      extracted_fields?: Record<string, unknown>
      template_version_id?: string | null
    }
    DocumentDetail: {
      id: string
      title: string
      status: components["schemas"]["DocumentStatus"]
      current_version_number: number
      author_id: string
      template_version_id: string | null
      created_at: string
      updated_at: string
      institution_id: string
      current_version: components["schemas"]["DocumentVersionResponse"]
      template_fields?: components["schemas"]["DocumentTemplateField"][]
    }
    DocumentDiffResponse: {
      document_id: string
      from_version_number: number
      to_version_number: number
      title_before: string
      title_after: string
      title_diff: components["schemas"]["SectionDiff"] | null
      changed_sections: Record<string, components["schemas"]["SectionDiff"]>
    }
    DocumentExportRequest: {
      expected_version_number: number
      format: "DOCX" | "PDF"
    }
    DocumentExportResponse: {
      job_id: string
      document_id: string
      state: components["schemas"]["JobState"]
      progress: number
      version_number: number
      format: "DOCX" | "PDF"
      download_url?: string | null
      expires_in?: number | null
      error?: string | null
    }
    DocumentGenerationRequest: {
      template_id: string
      transcript_ids: string[]
      extra_context?: string | null
    }
    DocumentListItem: {
      id: string
      title: string
      status: components["schemas"]["DocumentStatus"]
      current_version_number: number
      author_id: string
      template_version_id: string | null
      created_at: string
      updated_at: string
    }
    DocumentListResponse: {
      items: components["schemas"]["DocumentListItem"][]
      total: number
      page: number
      page_size: number
      total_pages: number
    }
    DocumentPatchRequest: {
      expected_version_number: number
      title?: string | null
      sections?: Record<string, string> | null
      change_note?: string | null
    }
    DocumentRestoreRequest: {
      source_version_number: number
      expected_version_number: number
      change_note?: string | null
    }
    DocumentReturnRequest: {
      expected_version_number: number
      justification: string
    }
    DocumentReviewFinding: {
      category: "INCONSISTENCY" | "ORTHOGRAPHY" | "TEMPLATE_DIVERGENCE"
      severity: "LOW" | "MEDIUM" | "HIGH"
      location: string
      issue: string
      suggestion: string
      evidence: string
    }
    DocumentReviewRequest: {
      expected_version_number: number
    }
    DocumentReviewResponse: {
      summary: string
      findings: components["schemas"]["DocumentReviewFinding"][]
      document_id: string
      version_number: number
    }
    DocumentStateChangeRequest: {
      expected_version_number: number
    }
    DocumentStatus: "DRAFT" | "IN_VALIDATION" | "APPROVED" | "RETURNED"
    DocumentTemplateField: {
      key: string
      label: string
      type: "text" | "date" | "list"
      required: boolean
    }
    DocumentVersionListResponse: {
      document_id: string
      current_version_number: number
      items: components["schemas"]["DocumentVersionSummary"][]
      total: number
      page: number
      page_size: number
      total_pages: number
    }
    DocumentVersionResponse: {
      id: string
      document_id: string
      version_number: number
      title: string
      sections: Record<string, string>
      extracted_fields: Record<string, unknown>
      status: components["schemas"]["DocumentStatus"]
      change_type: string
      change_note: string | null
      restored_from_version_number: number | null
      llm_provider: string | null
      llm_model: string | null
      llm_input_tokens: number | null
      llm_output_tokens: number | null
      editor_id: string
      created_at: string
    }
    DocumentVersionSummary: {
      id: string
      version_number: number
      title: string
      status: components["schemas"]["DocumentStatus"]
      change_type: string
      change_note: string | null
      restored_from_version_number: number | null
      llm_provider: string | null
      llm_model: string | null
      llm_input_tokens: number | null
      llm_output_tokens: number | null
      editor_id: string
      created_at: string
    }
    ForgotPasswordRequest: {
      email: string
    }
    HTTPValidationError: {
      detail?: components["schemas"]["ValidationError"][]
    }
    InstitutionDetailResponse: {
      id: string
      name: string
      institution_type: string
      cnpj: string
      email: string
      phone: string | null
      address: string | null
      ai_processing_enabled: boolean
      allow_author_self_approval: boolean
      retention_days: number
      quota_transcription_minutes?: number | null
      quota_llm_tokens?: number | null
      quota_storage_bytes?: number | null
      created_at: string
      usage?: components["schemas"]["InstitutionUsageResponse"] | null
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
    InstitutionProfileUpdate: {
      name?: string | null
      email?: string | null
      phone?: string | null
      address?: string | null
      retention_days?: number | null
      quota_transcription_minutes?: number | null
      quota_llm_tokens?: number | null
      quota_storage_bytes?: number | null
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
      allow_author_self_approval?: boolean
    }
    InstitutionUsageResponse: {
      period_start: string
      period_end: string
      transcription_minutes: components["schemas"]["QuotaMetricResponse"]
      llm_tokens: components["schemas"]["QuotaMetricResponse"]
      storage_bytes: components["schemas"]["QuotaMetricResponse"]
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
      compression?: components["schemas"]["VideoCompressionDetails"] | null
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
      duration_seconds?: number | null
      audio_codec?: string | null
      video_codec?: string | null
      width?: number | null
      height?: number | null
      has_audio?: boolean | null
      validation_error?: string | null
      status: string
      created_at: string
      latest_transcript_id?: string | null
      source_media_id?: string | null
      preview_url: string | null
      download_url: string | null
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
      duration_seconds?: number | null
      audio_codec?: string | null
      video_codec?: string | null
      width?: number | null
      height?: number | null
      has_audio?: boolean | null
      validation_error?: string | null
      status: string
      created_at: string
      latest_transcript_id?: string | null
      source_media_id?: string | null
    }
    MediaShareRequest: {
      user_id: string
    }
    MediaShareResponse: {
      media_id: string
      user_id: string
    }
    MergeSpeakersRequest: {
      target_speaker_id: string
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
    PaginatedTranscriptsResponse: {
      items: components["schemas"]["TranscriptSummaryResponse"][]
      total: number
      page: number
      page_size: number
      total_pages: number
    }
    PaginatedUsersResponse: {
      items: components["schemas"]["UserResponse"][]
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
    QuotaMetricResponse: {
      used: number
      limit: number
      default_limit: number
      unit: "minutes" | "tokens" | "bytes"
      percent_used: number
      exceeded: boolean
    }
    ReadinessResponse: {
      status: string
      checks: Record<string, string>
      request_id: string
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
    RenameSpeakerRequest: {
      name: string
    }
    ResetPasswordRequest: {
      token: string
      new_password: string
    }
    Role: "ADMIN" | "EMPLOYEE"
    SearchCounts: {
      document: number
      media: number
      transcript: number
    }
    SearchResponse: {
      items: components["schemas"]["SearchResultItem"][]
      total: number
      page: number
      page_size: number
      total_pages: number
      counts: components["schemas"]["SearchCounts"]
    }
    SearchResultItem: {
      type: "document" | "media" | "transcript"
      id: string
      title: string
      snippet?: string | null
      status?: string | null
      media_id?: string | null
      segment_start_ms?: number | null
      updated_at: string
    }
    SectionDiff: {
      before: string | null
      after: string | null
      unified_diff: string
    }
    SectionRegenerationRequest: {
      expected_version_number: number
      instruction?: string | null
      source_material?: string | null
    }
    SegmentEditRequest: {
      text?: string | null
      speaker_id?: string | null
    }
    SegmentResponse: {
      id: string
      transcript_id: string
      speaker_id: string | null
      speaker: components["schemas"]["SpeakerResponse"] | null
      start_ms: number
      end_ms: number
      text: string
      confidence: number | null
    }
    SpeakerResponse: {
      id: string
      name: string
    }
    SubjectAuditEvent: {
      id: string
      action: string
      resource_type: string
      resource_id: string | null
      ip_address: string | null
      created_at: string
    }
    SubjectDocument: {
      id: string
      title: string
      status: string
      current_version_number: number
      created_at: string
      updated_at: string
    }
    SubjectDocumentVersion: {
      document_id: string
      version_number: number
      status: string
      change_type: string
      created_at: string
    }
    SubjectJob: {
      id: string
      type: string
      state: string
      created_at: string
    }
    SubjectMedia: {
      id: string
      original_filename: string
      content_type: string
      size_bytes: number
      status: string
      created_at: string
    }
    SubjectProfile: {
      id: string
      name: string
      email: string
      role: string
      status: string
      created_at: string
      anonymized_at: string | null
    }
    SubjectTemplate: {
      id: string
      name: string
      created_at: string
    }
    SubjectTranscriptEdit: {
      transcript_id: string
      version: number
      action: string
      created_at: string
    }
    TemplateBodyFormat: "HTML" | "DOCX"
    TemplateDetail: {
      id: string
      institution_id: string | null
      name: string
      category: string
      description: string | null
      is_system_default: boolean
      is_active: boolean
      current_version_number: number
      created_at: string
      updated_at: string
      system_key: string | null
      current_version: components["schemas"]["TemplateVersionResponse"]
    }
    TemplateFieldDefinition: {
      key: string
      label: string
      type: "text" | "date" | "list"
      required: boolean
      description?: string | null
      validation?: Record<string, unknown>
    }
    TemplateListItem: {
      id: string
      institution_id: string | null
      name: string
      category: string
      description: string | null
      is_system_default: boolean
      is_active: boolean
      current_version_number: number
      created_at: string
      updated_at: string
    }
    TemplateListResponse: {
      items: components["schemas"]["TemplateListItem"][]
      total: number
      page: number
      page_size: number
      total_pages: number
    }
    TemplateMetadataPatch: {
      name?: string | null
      category?: string | null
      description?: string | null
      is_active?: boolean | null
    }
    TemplateVersionInput: {
      fields_schema: components["schemas"]["TemplateFieldDefinition"][]
      body_format: components["schemas"]["TemplateBodyFormat"]
      body_content?: string | null
      docx_base64?: string | null
    }
    TemplateVersionListResponse: {
      template_id: string
      current_version_number: number
      items: components["schemas"]["TemplateVersionSummary"][]
      total: number
      page: number
      page_size: number
      total_pages: number
    }
    TemplateVersionResponse: {
      id: string
      template_id: string
      version_number: number
      fields_schema: components["schemas"]["TemplateFieldDefinition"][]
      body_format: components["schemas"]["TemplateBodyFormat"]
      body_content: string | null
      docx_base64: string | null
      published_by_id: string | null
      created_at: string
    }
    TemplateVersionSummary: {
      id: string
      template_id: string
      version_number: number
      fields_schema: components["schemas"]["TemplateFieldDefinition"][]
      body_format: components["schemas"]["TemplateBodyFormat"]
      published_by_id: string | null
      created_at: string
    }
    TokenResponse: {
      access_token: string
      refresh_token: string
      token_type?: string
      expires_in?: number
    }
    TranscriptEditResponse: {
      id: string
      transcript_id: string
      editor_id: string
      version: number
      action: string
      details: Record<string, unknown>
      created_at: string
    }
    TranscriptEditsResponse: {
      transcript_id: string
      current_version: number
      items: components["schemas"]["TranscriptEditResponse"][]
      total: number
    }
    TranscriptResponse: {
      id: string
      media_id: string
      language: string
      version: number
      speakers: components["schemas"]["SpeakerResponse"][]
    }
    TranscriptSegmentsResponse: {
      transcript: components["schemas"]["TranscriptResponse"]
      items: components["schemas"]["SegmentResponse"][]
      total: number
      page: number
      page_size: number
      total_pages: number
    }
    TranscriptSummaryResponse: {
      id: string
      media_id: string
      media_filename: string
      language: string
      version: number
      speakers_count: number
      segments_count: number
      created_at: string
      updated_at: string
    }
    TranscriptionRequest: {
      language?: string
      expected_speakers?: number | null
    }
    UpdateUserRequest: {
      name?: string | null
      role?: string | null
      status?: string | null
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
    UploadPartRequest: {
      part_number: number
      etag: string
    }
    UploadStatusResponse: {
      media_id: string
      status: string
      validation_error?: string | null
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
    UserResponse: {
      id: string
      institution_id: string
      name: string
      email: string
      role: components["schemas"]["Role"]
      status: components["schemas"]["UserStatus"]
      created_at: string
    }
    UserStatus: "ACTIVE" | "INACTIVE"
    ValidationError: {
      loc: (string | number)[]
      msg: string
      type: string
      input?: unknown
      ctx?: Record<string, unknown>
    }
    VideoCompressionDetails: {
      profile: components["schemas"]["CompressionProfile"]
      original_size_bytes: number
      output_media_id?: string | null
      output_filename?: string | null
      output_size_bytes?: number | null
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
  update_ai_processing_consent_api_v1_institutions_ai_processing_consent_patch: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["AIProcessingConsentUpdate"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["AIProcessingConsentResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_document_approval_policy_api_v1_institutions_document_approval_policy_get: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentApprovalPolicyResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  update_document_approval_policy_api_v1_institutions_document_approval_policy_patch: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentApprovalPolicyUpdate"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentApprovalPolicyResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_institution_api_v1_institution_get: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["InstitutionDetailResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  update_institution_api_v1_institution_patch: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["InstitutionProfileUpdate"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["InstitutionDetailResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  create_data_subject_request_api_v1_lgpd_data_subject_requests_post: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DataSubjectRequestCreate"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DataSubjectRequestResponse"]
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
        Authorization?: string | null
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
  get_audit_log_api_v1_audit__log_id__get: {
    parameters: {
      path: {
        log_id: string
      }
      header?: {
        Authorization?: string | null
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
  list_transcripts_api_v1_transcripts_get: {
    parameters: {
      query?: {
        media_id?: string | null
        search?: string | null
        sort_by?: "created_at" | "updated_at"
        sort_order?: "asc" | "desc"
        page?: number
        page_size?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["PaginatedTranscriptsResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_transcript_endpoint_api_v1_transcripts__transcript_id__get: {
    parameters: {
      path: {
        transcript_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TranscriptResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  list_segments_api_v1_transcripts__transcript_id__segments_get: {
    parameters: {
      path: {
        transcript_id: string
      }
      query?: {
        page?: number
        page_size?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TranscriptSegmentsResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_segment_api_v1_transcripts__transcript_id__segments__segment_id__get: {
    parameters: {
      path: {
        transcript_id: string
        segment_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["SegmentResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  edit_segment_api_v1_transcripts__transcript_id__segments__segment_id__patch: {
    parameters: {
      path: {
        transcript_id: string
        segment_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["SegmentEditRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["SegmentResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  rename_speaker_api_v1_transcripts__transcript_id__speakers__speaker_id__patch: {
    parameters: {
      path: {
        transcript_id: string
        speaker_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["RenameSpeakerRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["SpeakerResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  merge_speakers_api_v1_transcripts__transcript_id__speakers__speaker_id__merge_post: {
    parameters: {
      path: {
        transcript_id: string
        speaker_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["MergeSpeakersRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["SpeakerResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  export_transcript_api_v1_transcripts__transcript_id__export_get: {
    parameters: {
      path: {
        transcript_id: string
      }
      query?: {
        format: "txt" | "docx" | "srt" | "vtt"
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
  list_edits_api_v1_transcripts__transcript_id__edits_get: {
    parameters: {
      path: {
        transcript_id: string
      }
      query?: {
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
          "application/json": components["schemas"]["TranscriptEditsResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  request_transcription_api_v1_media__media_id__transcribe_post: {
    parameters: {
      path: {
        media_id: string
      }
      header?: {
        "Idempotency-Key"?: string | null
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["TranscriptionRequest"]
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
  request_compression_api_v1_media__media_id__compress_post: {
    parameters: {
      path: {
        media_id: string
      }
      header?: {
        "Idempotency-Key"?: string | null
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["CompressionRequest"]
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
  list_templates_api_v1_templates_get: {
    parameters: {
      query?: {
        category?: string | null
        include_inactive?: boolean
        page?: number
        page_size?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TemplateListResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  create_template_api_v1_templates_post: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateTemplateRequest"]
      }
    }
    responses: {
      "201": {
        content: {
          "application/json": components["schemas"]["TemplateDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_template_endpoint_api_v1_templates__template_id__get: {
    parameters: {
      path: {
        template_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TemplateDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  update_template_api_v1_templates__template_id__patch: {
    parameters: {
      path: {
        template_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["TemplateMetadataPatch"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TemplateDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  deactivate_template_api_v1_templates__template_id__delete: {
    parameters: {
      path: {
        template_id: string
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
  list_versions_api_v1_templates__template_id__versions_get: {
    parameters: {
      path: {
        template_id: string
      }
      query?: {
        page?: number
        page_size?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TemplateVersionListResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  publish_version_api_v1_templates__template_id__versions_post: {
    parameters: {
      path: {
        template_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["TemplateVersionInput"]
      }
    }
    responses: {
      "201": {
        content: {
          "application/json": components["schemas"]["TemplateVersionResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_version_endpoint_api_v1_templates__template_id__versions__version_number__get: {
    parameters: {
      path: {
        template_id: string
        version_number: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["TemplateVersionResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  generate_document_api_v1_documents_generate_post: {
    parameters: {
      header?: {
        "Idempotency-Key"?: string | null
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentGenerationRequest"]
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
  list_documents_api_v1_documents_get: {
    parameters: {
      query?: {
        page?: number
        page_size?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentListResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  create_document_api_v1_documents_post: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentCreateRequest"]
      }
    }
    responses: {
      "201": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  list_pending_validation_documents_api_v1_documents_pending_validation_get: {
    parameters: {
      query?: {
        page?: number
        page_size?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentListResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  submit_document_for_validation_api_v1_documents__document_id__submit_validation_post: {
    parameters: {
      path: {
        document_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentStateChangeRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  approve_document_endpoint_api_v1_documents__document_id__approve_post: {
    parameters: {
      path: {
        document_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentStateChangeRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  return_document_endpoint_api_v1_documents__document_id__return_post: {
    parameters: {
      path: {
        document_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentReturnRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_document_endpoint_api_v1_documents__document_id__get: {
    parameters: {
      path: {
        document_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  update_document_api_v1_documents__document_id__patch: {
    parameters: {
      path: {
        document_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentPatchRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  review_document_api_v1_documents__document_id__review_post: {
    parameters: {
      path: {
        document_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentReviewRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentReviewResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  request_document_export_api_v1_documents__document_id__exports_post: {
    parameters: {
      path: {
        document_id: string
      }
      header?: {
        "Idempotency-Key"?: string | null
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentExportRequest"]
      }
    }
    responses: {
      "202": {
        content: {
          "application/json": components["schemas"]["DocumentExportResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_document_export_api_v1_documents__document_id__exports__job_id__get: {
    parameters: {
      path: {
        document_id: string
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
          "application/json": components["schemas"]["DocumentExportResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  complete_document_field_api_v1_documents__document_id__fields__field_key__patch: {
    parameters: {
      path: {
        document_id: string
        field_key: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["CompleteDocumentFieldRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  regenerate_document_section_api_v1_documents__document_id__sections__section_key__regenerate_post: {
    parameters: {
      path: {
        document_id: string
        section_key: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["SectionRegenerationRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  list_document_versions_api_v1_documents__document_id__versions_get: {
    parameters: {
      path: {
        document_id: string
      }
      query?: {
        page?: number
        page_size?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentVersionListResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  get_document_version_api_v1_documents__document_id__versions__version_number__get: {
    parameters: {
      path: {
        document_id: string
        version_number: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentVersionResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  diff_document_versions_api_v1_documents__document_id__diff_get: {
    parameters: {
      path: {
        document_id: string
      }
      query?: {
        from_version: number
        to_version: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDiffResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  restore_document_version_api_v1_documents__document_id__restore_post: {
    parameters: {
      path: {
        document_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["DocumentRestoreRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DocumentDetail"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  list_users_api_v1_users_get: {
    parameters: {
      query?: {
        page?: number
        page_size?: number
        search?: string | null
        sort_by?: "created_at" | "name" | "email" | "role" | "status"
        sort_order?: "asc" | "desc"
        role?: string | null
        status?: string | null
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["PaginatedUsersResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  create_user_api_v1_users_post: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["CreateUserRequest"]
      }
    }
    responses: {
      "201": {
        content: {
          "application/json": components["schemas"]["UserResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  update_user_api_v1_users__user_id__patch: {
    parameters: {
      path: {
        user_id: string
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody: {
      content: {
        "application/json": components["schemas"]["UpdateUserRequest"]
      }
    }
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["UserResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  search_api_v1_search_get: {
    parameters: {
      query?: {
        q: string
        types?: string | null
        page?: number
        page_size?: number
      }
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["SearchResponse"]
        }
      }
      "422": {
        content: {
          "application/json": components["schemas"]["HTTPValidationError"]
        }
      }
    }
  }
  dashboard_summary_api_v1_dashboard_summary_get: {
    parameters: {
      header?: {
        Authorization?: string | null
      }
    }
    requestBody?: never
    responses: {
      "200": {
        content: {
          "application/json": components["schemas"]["DashboardSummaryResponse"]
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
  "/api/v1/institutions/ai-processing-consent": {
    patch: operations["update_ai_processing_consent_api_v1_institutions_ai_processing_consent_patch"]
  }
  "/api/v1/institutions/document-approval-policy": {
    get: operations["get_document_approval_policy_api_v1_institutions_document_approval_policy_get"]
    patch: operations["update_document_approval_policy_api_v1_institutions_document_approval_policy_patch"]
  }
  "/api/v1/institution": {
    get: operations["get_institution_api_v1_institution_get"]
    patch: operations["update_institution_api_v1_institution_patch"]
  }
  "/api/v1/lgpd/data-subject-requests": {
    post: operations["create_data_subject_request_api_v1_lgpd_data_subject_requests_post"]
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
  "/api/v1/transcripts": {
    get: operations["list_transcripts_api_v1_transcripts_get"]
  }
  "/api/v1/transcripts/{transcript_id}": {
    get: operations["get_transcript_endpoint_api_v1_transcripts__transcript_id__get"]
  }
  "/api/v1/transcripts/{transcript_id}/segments": {
    get: operations["list_segments_api_v1_transcripts__transcript_id__segments_get"]
  }
  "/api/v1/transcripts/{transcript_id}/segments/{segment_id}": {
    get: operations["get_segment_api_v1_transcripts__transcript_id__segments__segment_id__get"]
    patch: operations["edit_segment_api_v1_transcripts__transcript_id__segments__segment_id__patch"]
  }
  "/api/v1/transcripts/{transcript_id}/speakers/{speaker_id}": {
    patch: operations["rename_speaker_api_v1_transcripts__transcript_id__speakers__speaker_id__patch"]
  }
  "/api/v1/transcripts/{transcript_id}/speakers/{speaker_id}/merge": {
    post: operations["merge_speakers_api_v1_transcripts__transcript_id__speakers__speaker_id__merge_post"]
  }
  "/api/v1/transcripts/{transcript_id}/export": {
    get: operations["export_transcript_api_v1_transcripts__transcript_id__export_get"]
  }
  "/api/v1/transcripts/{transcript_id}/edits": {
    get: operations["list_edits_api_v1_transcripts__transcript_id__edits_get"]
  }
  "/api/v1/media/{media_id}/transcribe": {
    post: operations["request_transcription_api_v1_media__media_id__transcribe_post"]
  }
  "/api/v1/media/{media_id}/compress": {
    post: operations["request_compression_api_v1_media__media_id__compress_post"]
  }
  "/api/v1/templates": {
    get: operations["list_templates_api_v1_templates_get"]
    post: operations["create_template_api_v1_templates_post"]
  }
  "/api/v1/templates/{template_id}": {
    get: operations["get_template_endpoint_api_v1_templates__template_id__get"]
    patch: operations["update_template_api_v1_templates__template_id__patch"]
    delete: operations["deactivate_template_api_v1_templates__template_id__delete"]
  }
  "/api/v1/templates/{template_id}/versions": {
    get: operations["list_versions_api_v1_templates__template_id__versions_get"]
    post: operations["publish_version_api_v1_templates__template_id__versions_post"]
  }
  "/api/v1/templates/{template_id}/versions/{version_number}": {
    get: operations["get_version_endpoint_api_v1_templates__template_id__versions__version_number__get"]
  }
  "/api/v1/documents/generate": {
    post: operations["generate_document_api_v1_documents_generate_post"]
  }
  "/api/v1/documents": {
    get: operations["list_documents_api_v1_documents_get"]
    post: operations["create_document_api_v1_documents_post"]
  }
  "/api/v1/documents/pending-validation": {
    get: operations["list_pending_validation_documents_api_v1_documents_pending_validation_get"]
  }
  "/api/v1/documents/{document_id}/submit-validation": {
    post: operations["submit_document_for_validation_api_v1_documents__document_id__submit_validation_post"]
  }
  "/api/v1/documents/{document_id}/approve": {
    post: operations["approve_document_endpoint_api_v1_documents__document_id__approve_post"]
  }
  "/api/v1/documents/{document_id}/return": {
    post: operations["return_document_endpoint_api_v1_documents__document_id__return_post"]
  }
  "/api/v1/documents/{document_id}": {
    get: operations["get_document_endpoint_api_v1_documents__document_id__get"]
    patch: operations["update_document_api_v1_documents__document_id__patch"]
  }
  "/api/v1/documents/{document_id}/review": {
    post: operations["review_document_api_v1_documents__document_id__review_post"]
  }
  "/api/v1/documents/{document_id}/exports": {
    post: operations["request_document_export_api_v1_documents__document_id__exports_post"]
  }
  "/api/v1/documents/{document_id}/exports/{job_id}": {
    get: operations["get_document_export_api_v1_documents__document_id__exports__job_id__get"]
  }
  "/api/v1/documents/{document_id}/fields/{field_key}": {
    patch: operations["complete_document_field_api_v1_documents__document_id__fields__field_key__patch"]
  }
  "/api/v1/documents/{document_id}/sections/{section_key}/regenerate": {
    post: operations["regenerate_document_section_api_v1_documents__document_id__sections__section_key__regenerate_post"]
  }
  "/api/v1/documents/{document_id}/versions": {
    get: operations["list_document_versions_api_v1_documents__document_id__versions_get"]
  }
  "/api/v1/documents/{document_id}/versions/{version_number}": {
    get: operations["get_document_version_api_v1_documents__document_id__versions__version_number__get"]
  }
  "/api/v1/documents/{document_id}/diff": {
    get: operations["diff_document_versions_api_v1_documents__document_id__diff_get"]
  }
  "/api/v1/documents/{document_id}/restore": {
    post: operations["restore_document_version_api_v1_documents__document_id__restore_post"]
  }
  "/api/v1/users": {
    get: operations["list_users_api_v1_users_get"]
    post: operations["create_user_api_v1_users_post"]
  }
  "/api/v1/users/{user_id}": {
    patch: operations["update_user_api_v1_users__user_id__patch"]
  }
  "/api/v1/search": {
    get: operations["search_api_v1_search_get"]
  }
  "/api/v1/dashboard/summary": {
    get: operations["dashboard_summary_api_v1_dashboard_summary_get"]
  }
}

export type AIProcessingConsentResponse = components["schemas"]["AIProcessingConsentResponse"]
export type AIProcessingConsentUpdate = components["schemas"]["AIProcessingConsentUpdate"]
export type AdministratorRegistrationData = components["schemas"]["AdministratorRegistrationData"]
export type AdministratorResponse = components["schemas"]["AdministratorResponse"]
export type AuditLogItemResponse = components["schemas"]["AuditLogItemResponse"]
export type CompleteDocumentFieldRequest = components["schemas"]["CompleteDocumentFieldRequest"]
export type CompleteUploadRequest = components["schemas"]["CompleteUploadRequest"]
export type CompressionProfile = components["schemas"]["CompressionProfile"]
export type CompressionRequest = components["schemas"]["CompressionRequest"]
export type CreateJobRequest = components["schemas"]["CreateJobRequest"]
export type CreateTemplateRequest = components["schemas"]["CreateTemplateRequest"]
export type CreateUserRequest = components["schemas"]["CreateUserRequest"]
export type DashboardActivity = components["schemas"]["DashboardActivity"]
export type DashboardDocumentsByStatus = components["schemas"]["DashboardDocumentsByStatus"]
export type DashboardProcessingJob = components["schemas"]["DashboardProcessingJob"]
export type DashboardSummaryResponse = components["schemas"]["DashboardSummaryResponse"]
export type DataSubjectErasure = components["schemas"]["DataSubjectErasure"]
export type DataSubjectExport = components["schemas"]["DataSubjectExport"]
export type DataSubjectRequestCreate = components["schemas"]["DataSubjectRequestCreate"]
export type DataSubjectRequestResponse = components["schemas"]["DataSubjectRequestResponse"]
export type DataSubjectRequestType = components["schemas"]["DataSubjectRequestType"]
export type DocumentApprovalPolicyResponse = components["schemas"]["DocumentApprovalPolicyResponse"]
export type DocumentApprovalPolicyUpdate = components["schemas"]["DocumentApprovalPolicyUpdate"]
export type DocumentCreateRequest = components["schemas"]["DocumentCreateRequest"]
export type DocumentDetail = components["schemas"]["DocumentDetail"]
export type DocumentDiffResponse = components["schemas"]["DocumentDiffResponse"]
export type DocumentExportRequest = components["schemas"]["DocumentExportRequest"]
export type DocumentExportResponse = components["schemas"]["DocumentExportResponse"]
export type DocumentGenerationRequest = components["schemas"]["DocumentGenerationRequest"]
export type DocumentListItem = components["schemas"]["DocumentListItem"]
export type DocumentListResponse = components["schemas"]["DocumentListResponse"]
export type DocumentPatchRequest = components["schemas"]["DocumentPatchRequest"]
export type DocumentRestoreRequest = components["schemas"]["DocumentRestoreRequest"]
export type DocumentReturnRequest = components["schemas"]["DocumentReturnRequest"]
export type DocumentReviewFinding = components["schemas"]["DocumentReviewFinding"]
export type DocumentReviewRequest = components["schemas"]["DocumentReviewRequest"]
export type DocumentReviewResponse = components["schemas"]["DocumentReviewResponse"]
export type DocumentStateChangeRequest = components["schemas"]["DocumentStateChangeRequest"]
export type DocumentStatus = components["schemas"]["DocumentStatus"]
export type DocumentTemplateField = components["schemas"]["DocumentTemplateField"]
export type DocumentVersionListResponse = components["schemas"]["DocumentVersionListResponse"]
export type DocumentVersionResponse = components["schemas"]["DocumentVersionResponse"]
export type DocumentVersionSummary = components["schemas"]["DocumentVersionSummary"]
export type ForgotPasswordRequest = components["schemas"]["ForgotPasswordRequest"]
export type HTTPValidationError = components["schemas"]["HTTPValidationError"]
export type InstitutionDetailResponse = components["schemas"]["InstitutionDetailResponse"]
export type InstitutionMeResponse = components["schemas"]["InstitutionMeResponse"]
export type InstitutionProfileUpdate = components["schemas"]["InstitutionProfileUpdate"]
export type InstitutionRegistrationData = components["schemas"]["InstitutionRegistrationData"]
export type InstitutionResponse = components["schemas"]["InstitutionResponse"]
export type InstitutionUsageResponse = components["schemas"]["InstitutionUsageResponse"]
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
export type MergeSpeakersRequest = components["schemas"]["MergeSpeakersRequest"]
export type MessageResponse = components["schemas"]["MessageResponse"]
export type PaginatedAuditLogsResponse = components["schemas"]["PaginatedAuditLogsResponse"]
export type PaginatedTranscriptsResponse = components["schemas"]["PaginatedTranscriptsResponse"]
export type PaginatedUsersResponse = components["schemas"]["PaginatedUsersResponse"]
export type PresignPartsRequest = components["schemas"]["PresignPartsRequest"]
export type PresignPartsResponse = components["schemas"]["PresignPartsResponse"]
export type QuotaMetricResponse = components["schemas"]["QuotaMetricResponse"]
export type ReadinessResponse = components["schemas"]["ReadinessResponse"]
export type RefreshRequest = components["schemas"]["RefreshRequest"]
export type RegistrationRequest = components["schemas"]["RegistrationRequest"]
export type RegistrationResponse = components["schemas"]["RegistrationResponse"]
export type RenameSpeakerRequest = components["schemas"]["RenameSpeakerRequest"]
export type ResetPasswordRequest = components["schemas"]["ResetPasswordRequest"]
export type Role = components["schemas"]["Role"]
export type SearchCounts = components["schemas"]["SearchCounts"]
export type SearchResponse = components["schemas"]["SearchResponse"]
export type SearchResultItem = components["schemas"]["SearchResultItem"]
export type SectionDiff = components["schemas"]["SectionDiff"]
export type SectionRegenerationRequest = components["schemas"]["SectionRegenerationRequest"]
export type SegmentEditRequest = components["schemas"]["SegmentEditRequest"]
export type SegmentResponse = components["schemas"]["SegmentResponse"]
export type SpeakerResponse = components["schemas"]["SpeakerResponse"]
export type SubjectAuditEvent = components["schemas"]["SubjectAuditEvent"]
export type SubjectDocument = components["schemas"]["SubjectDocument"]
export type SubjectDocumentVersion = components["schemas"]["SubjectDocumentVersion"]
export type SubjectJob = components["schemas"]["SubjectJob"]
export type SubjectMedia = components["schemas"]["SubjectMedia"]
export type SubjectProfile = components["schemas"]["SubjectProfile"]
export type SubjectTemplate = components["schemas"]["SubjectTemplate"]
export type SubjectTranscriptEdit = components["schemas"]["SubjectTranscriptEdit"]
export type TemplateBodyFormat = components["schemas"]["TemplateBodyFormat"]
export type TemplateDetail = components["schemas"]["TemplateDetail"]
export type TemplateFieldDefinition = components["schemas"]["TemplateFieldDefinition"]
export type TemplateListItem = components["schemas"]["TemplateListItem"]
export type TemplateListResponse = components["schemas"]["TemplateListResponse"]
export type TemplateMetadataPatch = components["schemas"]["TemplateMetadataPatch"]
export type TemplateVersionInput = components["schemas"]["TemplateVersionInput"]
export type TemplateVersionListResponse = components["schemas"]["TemplateVersionListResponse"]
export type TemplateVersionResponse = components["schemas"]["TemplateVersionResponse"]
export type TemplateVersionSummary = components["schemas"]["TemplateVersionSummary"]
export type TokenResponse = components["schemas"]["TokenResponse"]
export type TranscriptEditResponse = components["schemas"]["TranscriptEditResponse"]
export type TranscriptEditsResponse = components["schemas"]["TranscriptEditsResponse"]
export type TranscriptResponse = components["schemas"]["TranscriptResponse"]
export type TranscriptSegmentsResponse = components["schemas"]["TranscriptSegmentsResponse"]
export type TranscriptSummaryResponse = components["schemas"]["TranscriptSummaryResponse"]
export type TranscriptionRequest = components["schemas"]["TranscriptionRequest"]
export type UpdateUserRequest = components["schemas"]["UpdateUserRequest"]
export type UploadInitRequest = components["schemas"]["UploadInitRequest"]
export type UploadInitResponse = components["schemas"]["UploadInitResponse"]
export type UploadPartRequest = components["schemas"]["UploadPartRequest"]
export type UploadStatusResponse = components["schemas"]["UploadStatusResponse"]
export type UserMeResponse = components["schemas"]["UserMeResponse"]
export type UserResponse = components["schemas"]["UserResponse"]
export type UserStatus = components["schemas"]["UserStatus"]
export type ValidationError = components["schemas"]["ValidationError"]
export type VideoCompressionDetails = components["schemas"]["VideoCompressionDetails"]
