import type { Page, Route } from "@playwright/test"

interface FakeState {
  institutionId: string
  userId: string
  institutionName: string
  cnpj: string
  adminName: string
  adminEmail: string
  mediaId: string
  transcriptId: string
  templateId: string
  documentId: string
  mediaUploaded: boolean
  transcriptJobId: string
  transcriptReady: boolean
  docJobId: string
  docVersion: number
  docStatus: "DRAFT" | "IN_VALIDATION" | "APPROVED" | "RETURNED"
  docDateCompleted: boolean
  exportJobId: string
}

function fulfillJson(route: Route, body: unknown, status = 200) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  })
}

/**
 * Simula os endpoints da API FastAPI e provedores fake (transcrição, LLM, S3 e exportação)
 * para execução determinística da suíte E2E da FE-17 sem depender de serviços externos.
 */
export async function installFakeDocflowApi(page: Page): Promise<FakeState> {
  const state: FakeState = {
    institutionId: "22222222-2222-4222-8222-222222222222",
    userId: "11111111-1111-4111-8111-111111111111",
    institutionName: "Escola Estadual Horizonte",
    cnpj: "11.222.333/0001-81",
    adminName: "Marina Silva",
    adminEmail: "marina@horizonte.edu.br",
    mediaId: "33333333-3333-4333-8333-333333333333",
    transcriptId: "44444444-4444-4444-8444-444444444444",
    templateId: "55555555-5555-4555-8555-555555555555",
    documentId: "66666666-6666-4666-8666-666666666666",
    mediaUploaded: false,
    transcriptJobId: "77777777-7777-4777-8777-777777777777",
    transcriptReady: false,
    docJobId: "88888888-8888-4888-8888-888888888888",
    docVersion: 1,
    docStatus: "DRAFT",
    docDateCompleted: false,
    exportJobId: "99999999-9999-4999-8999-999999999999",
  }

  const buildDocumentDetail = () => ({
    id: state.documentId,
    title: "Ata de reunião — Reunião Pedagógica",
    status: state.docStatus,
    current_version_number: state.docVersion,
    author_id: state.userId,
    template_version_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
    created_at: "2026-05-10T15:00:00Z",
    updated_at: "2026-05-10T15:05:00Z",
    institution_id: state.institutionId,
    current_version: {
      id: `ver-${state.docVersion}`,
      document_id: state.documentId,
      version_number: state.docVersion,
      title: "Ata de reunião — Reunião Pedagógica",
      sections: {
        data_reuniao: state.docDateCompleted ? "2026-05-22" : "",
        pauta: "Definição do calendário escolar do segundo semestre.",
      },
      extracted_fields: {
        data_reuniao: state.docDateCompleted
          ? {
              value: "2026-05-22",
              status: "FILLED",
              confidence: 1,
              evidences: [],
            }
          : {
              value: null,
              status: "PENDING",
              confidence: 0,
              evidences: [],
              missing_reason: "Data oficial não mencionada na gravação.",
            },
        pauta: {
          value: "Definição do calendário escolar do segundo semestre.",
          status: "FILLED",
          confidence: 0.96,
          evidences: [
            {
              transcript_id: state.transcriptId,
              segment_id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
              start_ms: 12000,
              end_ms: 42000,
              quote: "Abrimos a reunião para definir o calendário escolar.",
            },
          ],
        },
      },
      status: state.docStatus,
      change_type: state.docVersion === 1 ? "GENERATED" : "EDITED",
      change_note: null,
      restored_from_version_number: null,
      llm_provider: "fake",
      llm_model: "fake-v1",
      llm_input_tokens: 120,
      llm_output_tokens: 60,
      editor_id: state.userId,
      created_at: "2026-05-10T15:05:00Z",
    },
  })

  await page.route("**/fake-s3/**", async (route) => {
    if (route.request().method() === "PUT") {
      return route.fulfill({
        status: 200,
        headers: {
          ETag: '"etag-part-1"',
          "Access-Control-Expose-Headers": "ETag",
        },
        body: "",
      })
    }
    return route.fulfill({
      status: 200,
      contentType: "application/pdf",
      body: "%PDF-1.4 fake-docflow-export",
    })
  })

  await page.route("**/api/v1/**", async (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname
    const method = request.method().toUpperCase()
    const rawBody = request.postData()
    const body = rawBody ? JSON.parse(rawBody) : undefined

    if (method === "POST" && path === "/api/v1/institutions/register") {
      state.institutionName = body.institution_name
      state.cnpj = body.cnpj
      state.adminName = body.admin_name
      state.adminEmail = body.admin_email
      return fulfillJson(
        route,
        {
          institution_id: state.institutionId,
          admin_user_id: state.userId,
        },
        201,
      )
    }

    if (method === "POST" && path === "/api/v1/auth/login") {
      return fulfillJson(route, {
        access_token: "e2e-access-token",
        refresh_token: "e2e-refresh-token",
        token_type: "bearer",
      })
    }

    if (method === "GET" && path === "/api/v1/auth/me") {
      return fulfillJson(route, {
        user: {
          id: state.userId,
          institution_id: state.institutionId,
          name: state.adminName,
          email: state.adminEmail,
          role: "ADMIN",
          status: "ACTIVE",
        },
        institution: {
          id: state.institutionId,
          name: state.institutionName,
          institution_type: "ESCOLA",
          cnpj: state.cnpj,
          email: state.adminEmail,
          phone: "",
          address: "",
        },
      })
    }

    if (method === "GET" && path === "/api/v1/dashboard/summary") {
      return fulfillJson(route, {
        documents_by_status: {
          DRAFT: state.docStatus === "DRAFT" ? 1 : 0,
          IN_VALIDATION: state.docStatus === "IN_VALIDATION" ? 1 : 0,
          APPROVED: state.docStatus === "APPROVED" ? 1 : 0,
          RETURNED: state.docStatus === "RETURNED" ? 1 : 0,
        },
        active_jobs: [],
        recent_activity: [],
      })
    }

    if (method === "GET" && path === "/api/v1/users") {
      return fulfillJson(route, {
        items: [
          {
            id: state.userId,
            institution_id: state.institutionId,
            name: state.adminName,
            email: state.adminEmail,
            role: "ADMIN",
            status: "ACTIVE",
            created_at: "2026-05-10T10:00:00Z",
          },
        ],
        total: 1,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    }

    if (method === "GET" && path === "/api/v1/media") {
      return fulfillJson(route, {
        items: state.mediaUploaded
          ? [
              {
                id: state.mediaId,
                filename: "reuniao-pedagogica.mp4",
                mime_type: "video/mp4",
                size_bytes: 1024 * 64,
                duration_seconds: 120,
                status: "READY",
                uploaded_by_id: state.userId,
                created_at: "2026-05-10T14:00:00Z",
                transcript_id: state.transcriptReady
                  ? state.transcriptId
                  : null,
              },
            ]
          : [],
        total: state.mediaUploaded ? 1 : 0,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    }

    if (method === "POST" && path === "/api/v1/media/uploads/init") {
      return fulfillJson(
        route,
        {
          media_id: state.mediaId,
          upload_id: "upload-e2e-1",
          part_size: 5 * 1024 * 1024,
          total_parts: 1,
        },
        201,
      )
    }

    if (
      method === "POST" &&
      path === `/api/v1/media/${state.mediaId}/uploads/presign-parts`
    ) {
      return fulfillJson(route, {
        parts: [
          {
            part_number: 1,
            url: `${url.origin}/fake-s3/part-1`,
          },
        ],
      })
    }

    if (
      method === "POST" &&
      path === `/api/v1/media/${state.mediaId}/uploads/complete`
    ) {
      state.mediaUploaded = true
      return fulfillJson(route, {
        media_id: state.mediaId,
        status: "READY",
      })
    }

    if (method === "GET" && path === `/api/v1/media/${state.mediaId}`) {
      return fulfillJson(route, {
        id: state.mediaId,
        filename: "reuniao-pedagogica.mp4",
        mime_type: "video/mp4",
        size_bytes: 1024 * 64,
        duration_seconds: 120,
        status: "READY",
        uploaded_by_id: state.userId,
        created_at: "2026-05-10T14:00:00Z",
        download_url: `${url.origin}/fake-s3/reuniao-pedagogica.mp4`,
        preview_url: `${url.origin}/fake-s3/reuniao-pedagogica.mp4`,
      })
    }

    if (method === "GET" && path === "/api/v1/jobs") {
      return fulfillJson(route, { items: [], total: 0 })
    }

    if (
      method === "POST" &&
      path === `/api/v1/media/${state.mediaId}/transcribe`
    ) {
      state.transcriptReady = true
      return fulfillJson(
        route,
        {
          id: state.transcriptJobId,
          institution_id: state.institutionId,
          type: "TRANSCRIPTION",
          state: "COMPLETED",
          progress: 100,
          progress_percent: 100,
          error: null,
          attempts: 1,
          resource_type: "TRANSCRIPT",
          resource_id: state.transcriptId,
          celery_task_id: "celery-tr-1",
          created_at: "2026-05-10T14:05:00Z",
          updated_at: "2026-05-10T14:05:05Z",
          compression: null,
        },
        202,
      )
    }

    if (method === "GET" && path === "/api/v1/transcripts") {
      return fulfillJson(route, {
        items: state.transcriptReady
          ? [
              {
                id: state.transcriptId,
                media_id: state.mediaId,
                media_filename: "reuniao-pedagogica.mp4",
                language: "pt-BR",
                speakers_count: 2,
                segments_count: 1,
                version: 1,
                updated_at: "2026-05-10T14:06:00Z",
              },
            ]
          : [],
        total: state.transcriptReady ? 1 : 0,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    }

    if (
      method === "GET" &&
      path === `/api/v1/transcripts/${state.transcriptId}`
    ) {
      return fulfillJson(route, {
        id: state.transcriptId,
        media_id: state.mediaId,
        language: "pt-BR",
        version: 1,
        speakers: [{ id: "spk-1", name: state.adminName }],
        updated_at: "2026-05-10T14:06:00Z",
      })
    }

    if (
      method === "GET" &&
      path === `/api/v1/transcripts/${state.transcriptId}/segments`
    ) {
      return fulfillJson(route, {
        items: [
          {
            id: "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
            speaker_id: "spk-1",
            speaker: { id: "spk-1", name: state.adminName },
            start_ms: 12000,
            end_ms: 42000,
            text: "Abrimos a reunião para definir o calendário escolar.",
            confidence: 0.96,
          },
        ],
        total: 1,
        page: 1,
        page_size: 200,
        total_pages: 1,
      })
    }

    if (method === "GET" && path === "/api/v1/templates") {
      return fulfillJson(route, {
        items: [
          {
            id: state.templateId,
            institution_id: null,
            name: "Ata de reunião",
            category: "ATA",
            description: "Modelo padrão para atas institucionais.",
            is_active: true,
            is_system_default: true,
            current_version_number: 1,
            updated_at: "2026-01-01T00:00:00Z",
          },
        ],
        total: 1,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    }

    if (
      method === "GET" &&
      path === `/api/v1/templates/${state.templateId}/versions`
    ) {
      return fulfillJson(route, {
        items: [
          {
            id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            version_number: 1,
            created_at: "2026-01-01T00:00:00Z",
            fields_schema: [
              {
                key: "data_reuniao",
                label: "Data da reunião",
                type: "date",
                required: true,
              },
              {
                key: "pauta",
                label: "Pauta",
                type: "text",
                required: true,
              },
            ],
          },
        ],
        total: 1,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    }

    if (method === "POST" && path === "/api/v1/documents/generate") {
      return fulfillJson(
        route,
        {
          id: state.docJobId,
          institution_id: state.institutionId,
          type: "DOCUMENT_GENERATION",
          state: "COMPLETED",
          progress: 100,
          progress_percent: 100,
          error: null,
          attempts: 1,
          resource_type: "DOCUMENT",
          resource_id: state.documentId,
          celery_task_id: "celery-doc-1",
          created_at: "2026-05-10T15:00:00Z",
          updated_at: "2026-05-10T15:00:05Z",
          compression: null,
        },
        202,
      )
    }

    if (method === "GET" && path === `/api/v1/documents/${state.documentId}`) {
      return fulfillJson(route, buildDocumentDetail())
    }

    if (
      method === "PATCH" &&
      path === `/api/v1/documents/${state.documentId}/fields/data_reuniao`
    ) {
      state.docDateCompleted = true
      state.docVersion += 1
      return fulfillJson(route, buildDocumentDetail())
    }

    if (
      method === "POST" &&
      path === `/api/v1/documents/${state.documentId}/submit-validation`
    ) {
      state.docStatus = "IN_VALIDATION"
      return fulfillJson(route, buildDocumentDetail())
    }

    if (method === "GET" && path === "/api/v1/documents") {
      return fulfillJson(route, {
        items: [
          {
            id: state.documentId,
            title: "Ata de reunião — Reunião Pedagógica",
            status: state.docStatus,
            current_version_number: state.docVersion,
            author_id: state.userId,
            template_version_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            created_at: "2026-05-10T15:00:00Z",
            updated_at: "2026-05-10T15:05:00Z",
          },
        ],
        total: 1,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    }

    if (method === "GET" && path === "/api/v1/documents/pending-validation") {
      const isPending = state.docStatus === "IN_VALIDATION"
      return fulfillJson(route, {
        items: isPending
          ? [
              {
                id: state.documentId,
                title: "Ata de reunião — Reunião Pedagógica",
                status: "IN_VALIDATION",
                current_version_number: state.docVersion,
                author_id: state.userId,
                template_version_id: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
                created_at: "2026-05-10T15:00:00Z",
                updated_at: "2026-05-10T15:05:00Z",
              },
            ]
          : [],
        total: isPending ? 1 : 0,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    }

    if (
      method === "GET" &&
      path === "/api/v1/institutions/document-approval-policy"
    ) {
      return fulfillJson(route, {
        institution_id: state.institutionId,
        allow_author_self_approval: true,
      })
    }

    if (
      method === "POST" &&
      path === `/api/v1/documents/${state.documentId}/approve`
    ) {
      state.docStatus = "APPROVED"
      return fulfillJson(route, buildDocumentDetail())
    }

    if (
      method === "POST" &&
      path === `/api/v1/documents/${state.documentId}/exports`
    ) {
      return fulfillJson(
        route,
        {
          job_id: state.exportJobId,
          document_id: state.documentId,
          state: "COMPLETED",
          progress: 100,
          version_number: state.docVersion,
          format: body.format,
          download_url: `${url.origin}/fake-s3/ata-v${state.docVersion}.${String(body.format).toLowerCase()}`,
          expires_in: 300,
          error: null,
        },
        202,
      )
    }

    return fulfillJson(
      route,
      { detail: `Rota E2E não mockada: ${method} ${path}` },
      404,
    )
  })

  return state
}
