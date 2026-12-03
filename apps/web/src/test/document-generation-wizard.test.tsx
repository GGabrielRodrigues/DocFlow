import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { Template, TranscriptItem, User } from "@/lib/types"
import { ApiDocumentWizardPage } from "@/modules/documents/ApiDocumentWizardPage"
import { ApiProblemError } from "@/lib/http-client"
import {
  DocumentFormPage,
  type DocumentWizardApiHandlers,
} from "@/modules/documents/DocumentFormPage"

const demoUser: User = {
  id: "11111111-1111-4111-8111-111111111111",
  institutionId: "22222222-2222-4222-8222-222222222222",
  name: "Marina Silva",
  email: "marina@instituicao.org",
  role: "Administrador da instituição",
  status: "Ativo",
}

const demoTemplates: Template[] = [
  {
    id: "33333333-3333-4333-8333-333333333333",
    institutionId: demoUser.institutionId,
    name: "Ata de reunião",
    type: "Ata",
    description:
      "Estrutura padrão para atas com participantes, pauta e decisões.",
    status: "Ativo",
    currentVersion: 2,
    versions: [
      {
        versionNumber: 2,
        createdAt: "2026-04-01T10:00:00Z",
        changeNote: "Versão atual com encaminhamentos",
        fields: [
          {
            id: "f-1",
            key: "data_reuniao",
            label: "Data da reunião",
            format: "Data",
            required: true,
          },
          {
            id: "f-2",
            key: "participantes",
            label: "Participantes",
            format: "Lista",
            required: true,
          },
          {
            id: "f-3",
            key: "pauta",
            label: "Pauta",
            format: "Texto",
            required: true,
          },
          {
            id: "f-4",
            key: "encaminhamentos",
            label: "Encaminhamentos",
            format: "Lista",
            required: true,
          },
        ],
      },
    ],
  },
]

const demoTranscripts: TranscriptItem[] = [
  {
    id: "44444444-4444-4444-8444-444444444444",
    institutionId: demoUser.institutionId,
    mediaId: "55555555-5555-4555-8555-555555555555",
    title: "Reunião Pedagógica — Maio",
    language: "pt-BR",
    speakersCount: 2,
    updatedAt: "2026-05-10T14:00:00Z",
    segments: [
      {
        id: "seg-1",
        speaker: "Marina Silva",
        startTime: "00:00:12",
        endTime: "00:00:45",
        text: "Abrimos a reunião com a pauta do calendário escolar do segundo semestre.",
        confidence: 0.96,
      },
      {
        id: "seg-2",
        speaker: "Carlos Eduardo",
        startTime: "00:01:05",
        endTime: "00:01:40",
        text: "Ficou definido o envio do orçamento revisado até sexta-feira por volta de quinze mil reais.",
        confidence: 0.72,
      },
    ],
  },
]

interface RecordedRequest {
  method: string
  url: string
  body?: unknown
  idempotencyKey?: string | null
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe("FE-12: Assistente de geração de documento (modo mock)", () => {
  it("percorre os 4 passos, exibe evidência clicável, destaca campos pendentes/ambíguos e valida antes de enviar", async () => {
    const user = userEvent.setup()
    const save = vi.fn()
    const onNavigate = vi.fn()

    render(
      <DocumentFormPage
        templates={demoTemplates}
        transcripts={demoTranscripts}
        user={demoUser}
        save={save}
        onNavigate={onNavigate}
      />,
    )

    // Passo 1: Escolher modelo
    expect(
      screen.getByRole("heading", { name: /passo 1: escolha o modelo/i }),
    ).toBeInTheDocument()
    await user.click(
      screen.getByRole("button", { name: /continuar para transcrições/i }),
    )

    // Passo 2: Escolher transcrição(ões)
    expect(
      screen.getByRole("heading", {
        name: /passo 2: selecione uma ou mais transcrições/i,
      }),
    ).toBeInTheDocument()
    await user.click(
      screen.getByRole("button", {
        name: /continuar para informações extras/i,
      }),
    )

    // Passo 3: Informações extras e gerar
    await user.type(
      screen.getByLabelText(/título do documento/i),
      "Ata da Reunião Pedagógica",
    )
    await user.type(
      screen.getByLabelText(/informações extras para a geração/i),
      "Local: Sala da Diretoria.",
    )
    await user.click(
      screen.getByRole("button", { name: /gerar documento com ia/i }),
    )

    // Passo 4: Revisão de campos, confiança e destaque de pendentes/ambíguos
    expect(
      screen.getByRole("heading", {
        name: /passo 4: revisão de campos e evidências/i,
      }),
    ).toBeInTheDocument()
    expect(screen.getByText(/2 campos requerem atenção/i)).toBeInTheDocument()

    // Evidência clicável exibe trecho da transcrição no painel lateral
    const evidenceButton = screen.getByRole("button", {
      name: /ver evidência \(00:01:05 · carlos eduardo\)/i,
    })
    await user.click(evidenceButton)

    const evidencePanel = screen.getByRole("complementary", {
      name: /evidência da transcrição/i,
    })
    expect(
      within(evidencePanel).getByText(
        /envio do orçamento revisado até sexta-feira/i,
      ),
    ).toBeInTheDocument()

    await user.click(
      within(evidencePanel).getByRole("button", {
        name: /abrir em transcrições/i,
      }),
    )
    expect(onNavigate).toHaveBeenCalledWith("transcripts")

    // Bloqueia envio para validação enquanto houver obrigatórios pendentes/ambíguos
    await user.click(
      screen.getByRole("button", { name: /enviar para validação/i }),
    )
    expect(screen.getByRole("alert")).toHaveTextContent(
      /complete ou confirme os campos obrigatórios pendentes/i,
    )
    expect(save).not.toHaveBeenCalled()

    // Completar campo pendente e confirmar ambíguo
    await user.type(
      screen.getByLabelText(/valor do campo data da reunião/i),
      "22/05/2026",
    )
    await user.click(screen.getByRole("button", { name: /confirmar valor/i }))

    expect(
      screen.queryByText(/campos? requer(em)? atenção/i),
    ).not.toBeInTheDocument()

    await user.click(
      screen.getByRole("button", { name: /enviar para validação/i }),
    )
    expect(save).toHaveBeenCalledTimes(1)
    const savedDoc = save.mock.calls[0]![0]
    expect(savedDoc.status).toBe("Em validação")
    expect(savedDoc.templateId).toBe(demoTemplates[0]!.id)
    expect(savedDoc.sourceTranscriptIds).toEqual([demoTranscripts[0]!.id])
  })

  it("permite salvar como rascunho mesmo quando há campos pendentes", async () => {
    const user = userEvent.setup()
    const save = vi.fn()

    render(
      <DocumentFormPage
        templates={demoTemplates}
        transcripts={demoTranscripts}
        user={demoUser}
        save={save}
      />,
    )

    await user.click(
      screen.getByRole("button", { name: /continuar para transcrições/i }),
    )
    await user.click(
      screen.getByRole("button", {
        name: /continuar para informações extras/i,
      }),
    )
    await user.click(
      screen.getByRole("button", { name: /gerar documento com ia/i }),
    )
    await user.click(screen.getByRole("button", { name: /salvar rascunho/i }))

    expect(save).toHaveBeenCalledTimes(1)
    expect(save.mock.calls[0]![0].status).toBe("Rascunho")
  })
})

describe("FE-12: Assistente de geração de documento integrado à API real", () => {
  it("gera documento via job, completa campo pendente e ambíguo pela API e envia para validação", async () => {
    const user = userEvent.setup()
    const onNavigate = vi.fn()
    const onOpenTranscript = vi.fn()
    const onNotify = vi.fn()

    const docId = "66666666-6666-4666-8666-666666666666"
    const jobId = "77777777-7777-4777-8777-777777777777"
    const transcriptId = demoTranscripts[0]!.id

    const makeDocumentDetail = (
      versionNumber: number,
      fieldsOverride: Record<string, unknown>,
    ) => ({
      id: docId,
      title: "Ata de reunião — Gerada por IA",
      status: "DRAFT",
      current_version_number: versionNumber,
      author_id: demoUser.id,
      template_version_id: "88888888-8888-4888-8888-888888888888",
      created_at: "2026-05-10T15:00:00Z",
      updated_at: "2026-05-10T15:00:00Z",
      institution_id: demoUser.institutionId,
      current_version: {
        id: `ver-${versionNumber}`,
        document_id: docId,
        version_number: versionNumber,
        title: "Ata de reunião — Gerada por IA",
        sections: { pauta: "Calendário escolar do segundo semestre." },
        extracted_fields: fieldsOverride,
        status: "DRAFT",
        change_type: versionNumber === 1 ? "GENERATED" : "EDITED",
        change_note: null,
        restored_from_version_number: null,
        llm_provider: "fake",
        llm_model: "fake-v1",
        llm_input_tokens: 120,
        llm_output_tokens: 80,
        editor_id: demoUser.id,
        created_at: "2026-05-10T15:00:00Z",
      },
    })

    const initialFields = {
      data_reuniao: {
        value: null,
        status: "PENDING",
        confidence: 0,
        evidences: [],
        missing_reason: "A data oficial não foi mencionada na gravação.",
      },
      pauta: {
        value: "Calendário escolar do segundo semestre.",
        status: "FILLED",
        confidence: 0.96,
        evidences: [
          {
            transcript_id: transcriptId,
            segment_id: "seg-1",
            start_ms: 12000,
            end_ms: 45000,
            quote: "Abrimos a reunião com a pauta do calendário escolar.",
          },
        ],
      },
      encaminhamentos: {
        value: ["Enviar orçamento revisado até sexta-feira"],
        status: "AMBIGUOUS",
        confidence: 0.72,
        evidences: [
          {
            transcript_id: transcriptId,
            segment_id: "seg-2",
            start_ms: 65000,
            end_ms: 100000,
            quote: "Ficou definido o envio do orçamento revisado.",
          },
        ],
        ambiguity_reason: "Valor aproximado mencionado com baixa confiança.",
      },
    }

    const recordedRequests: RecordedRequest[] = []

    let jobPollCount = 0

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString()
      const method = (init?.method ?? "GET").toUpperCase()
      const body =
        typeof init?.body === "string" ? JSON.parse(init.body) : undefined
      const headers = new Headers(init?.headers)
      recordedRequests.push({
        method,
        url,
        body,
        idempotencyKey: headers.get("Idempotency-Key"),
      })

      if (method === "GET" && url.includes("/api/v1/transcripts")) {
        return jsonResponse({
          items: [
            {
              id: transcriptId,
              media_id: demoTranscripts[0]!.mediaId,
              media_filename: "Reunião Pedagógica — Maio.mp4",
              language: "pt-BR",
              speakers_count: 2,
              segments_count: 2,
              version: 1,
              updated_at: "2026-05-10T14:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 100,
          total_pages: 1,
        })
      }

      if (method === "POST" && url.endsWith("/api/v1/documents/generate")) {
        return jsonResponse(
          {
            id: jobId,
            institution_id: demoUser.institutionId,
            type: "DOCUMENT_GENERATION",
            state: "QUEUED",
            progress: 0,
            progress_percent: 0,
            error: null,
            attempts: 1,
            resource_type: "DOCUMENT",
            resource_id: docId,
            celery_task_id: "celery-1",
            created_at: "2026-05-10T15:00:00Z",
            updated_at: "2026-05-10T15:00:00Z",
            compression: null,
          },
          202,
        )
      }

      if (method === "GET" && url.endsWith(`/api/v1/jobs/${jobId}`)) {
        jobPollCount += 1
        return jsonResponse({
          id: jobId,
          institution_id: demoUser.institutionId,
          type: "DOCUMENT_GENERATION",
          state: jobPollCount >= 1 ? "COMPLETED" : "PROCESSING",
          progress: 100,
          progress_percent: 100,
          error: null,
          attempts: 1,
          resource_type: "DOCUMENT",
          resource_id: docId,
          celery_task_id: "celery-1",
          created_at: "2026-05-10T15:00:00Z",
          updated_at: "2026-05-10T15:00:05Z",
          compression: null,
        })
      }

      if (method === "GET" && url.endsWith(`/api/v1/documents/${docId}`)) {
        return jsonResponse(makeDocumentDetail(1, initialFields))
      }

      if (
        method === "PATCH" &&
        url.endsWith(`/api/v1/documents/${docId}/fields/data_reuniao`)
      ) {
        return jsonResponse(
          makeDocumentDetail(2, {
            ...initialFields,
            data_reuniao: {
              value: body.value,
              status: "FILLED",
              confidence: 1,
              evidences: [],
            },
          }),
        )
      }

      if (
        method === "PATCH" &&
        url.endsWith(`/api/v1/documents/${docId}/fields/encaminhamentos`)
      ) {
        return jsonResponse(
          makeDocumentDetail(3, {
            ...initialFields,
            data_reuniao: {
              value: "2026-05-22",
              status: "FILLED",
              confidence: 1,
              evidences: [],
            },
            encaminhamentos: {
              value: body.value,
              status: "FILLED",
              confidence: 1,
              evidences: initialFields.encaminhamentos.evidences,
            },
          }),
        )
      }

      if (
        method === "POST" &&
        url.endsWith(`/api/v1/documents/${docId}/submit-validation`)
      ) {
        return jsonResponse({
          ...makeDocumentDetail(3, initialFields),
          status: "IN_VALIDATION",
        })
      }

      return jsonResponse({ detail: `Rota não mockada: ${method} ${url}` }, 404)
    })

    const queryClient = new QueryClient()

    render(
      <QueryClientProvider client={queryClient}>
        <ApiDocumentWizardPage
          templates={demoTemplates}
          user={demoUser}
          onNavigate={onNavigate}
          onOpenTranscript={onOpenTranscript}
          onNotify={onNotify}
          pollIntervalMs={5}
        />
      </QueryClientProvider>,
    )

    // Passo 1 → Passo 2
    await user.click(
      screen.getByRole("button", { name: /continuar para transcrições/i }),
    )
    await screen.findByText(/reunião pedagógica — maio/i)

    // Passo 2 → Passo 3
    await user.click(
      screen.getByRole("button", {
        name: /continuar para informações extras/i,
      }),
    )
    await user.type(
      screen.getByLabelText(/informações extras para a geração/i),
      "Local: Auditório central",
    )
    await user.click(
      screen.getByRole("button", { name: /gerar documento com ia/i }),
    )

    // Aguarda polling concluir e abrir Passo 4
    await screen.findByRole("heading", {
      name: /passo 4: revisão de campos e evidências/i,
    })
    expect(screen.getByText(/2 campos requerem atenção/i)).toBeInTheDocument()

    // Evidência clicável + atalho direto para a transcrição específica
    const evidencePanel = screen.getByRole("complementary", {
      name: /evidência da transcrição/i,
    })
    expect(
      within(evidencePanel).getByText(
        /abrimos a reunião com a pauta do calendário escolar/i,
      ),
    ).toBeInTheDocument()
    await user.click(
      within(evidencePanel).getByRole("button", {
        name: /abrir em transcrições/i,
      }),
    )
    expect(onOpenTranscript).toHaveBeenCalledWith(transcriptId)

    // Completa campo pendente (data convertida para ISO YYYY-MM-DD)
    await user.type(
      screen.getByLabelText(/valor do campo data da reunião/i),
      "22/05/2026",
    )
    await user.click(screen.getByRole("button", { name: /salvar campo/i }))

    await waitFor(() => {
      expect(screen.getByText(/1 campo requer atenção/i)).toBeInTheDocument()
    })

    // Confirma campo ambíguo (lista serializada como array de strings)
    await user.click(screen.getByRole("button", { name: /confirmar valor/i }))
    await waitFor(() => {
      expect(
        screen.queryByText(/campos? requer(em)? atenção/i),
      ).not.toBeInTheDocument()
    })

    // Envia para validação usando expected_version_number = 3
    await user.click(
      screen.getByRole("button", { name: /enviar para validação/i }),
    )
    await waitFor(() => {
      expect(onNavigate).toHaveBeenCalledWith("documents")
    })

    const generateReq = recordedRequests.find((req) =>
      req.url.endsWith("/api/v1/documents/generate"),
    )
    expect(generateReq?.idempotencyKey).toBeTruthy()
    expect(generateReq?.body).toEqual({
      template_id: demoTemplates[0]!.id,
      transcript_ids: [transcriptId],
      extra_context: "Local: Auditório central",
    })

    const completeDateReq = recordedRequests.find((req) =>
      req.url.endsWith(`/api/v1/documents/${docId}/fields/data_reuniao`),
    )
    expect(completeDateReq?.body).toEqual({
      expected_version_number: 1,
      value: "2026-05-22",
    })

    const completeListReq = recordedRequests.find((req) =>
      req.url.endsWith(`/api/v1/documents/${docId}/fields/encaminhamentos`),
    )
    expect(completeListReq?.body).toEqual({
      expected_version_number: 2,
      value: ["Enviar orçamento revisado até sexta-feira"],
    })

    const submitReq = recordedRequests.find((req) =>
      req.url.endsWith(`/api/v1/documents/${docId}/submit-validation`),
    )
    expect(submitReq?.body).toEqual({ expected_version_number: 3 })
  })
})

describe("Envio para validação: falhas depois de gravar", () => {
  const docId = "99999999-9999-4999-8999-999999999999"

  function renderWizard(
    submitForValidation: DocumentWizardApiHandlers["submitForValidation"],
  ) {
    const onCompletedNavigation = vi.fn()
    const loadGeneratedDocument = vi
      .fn()
      .mockResolvedValueOnce({
        documentId: docId,
        versionNumber: 2,
        title: "Ata gerada",
        fields: [],
      })
      .mockResolvedValue({
        documentId: docId,
        versionNumber: 3,
        title: "Ata gerada",
        fields: [],
      })
    const handlers: DocumentWizardApiHandlers = {
      startGeneration: vi.fn().mockResolvedValue({
        id: "job-1",
        state: "COMPLETED",
        resource_id: docId,
      }),
      pollJob: vi.fn(),
      cancelJob: vi.fn(),
      loadGeneratedDocument,
      completeField: vi.fn(),
      updateTitle: vi.fn(),
      submitForValidation,
      onCompletedNavigation,
    }
    render(
      <DocumentFormPage
        templates={demoTemplates}
        transcripts={demoTranscripts}
        user={demoUser}
        save={vi.fn()}
        apiHandlers={handlers}
      />,
    )
    return { onCompletedNavigation, loadGeneratedDocument }
  }

  async function generateAndSubmit() {
    const user = userEvent.setup()
    await user.click(
      screen.getByRole("button", { name: /continuar para transcrições/i }),
    )
    await user.click(
      screen.getByRole("button", {
        name: /continuar para informações extras/i,
      }),
    )
    await user.click(
      screen.getByRole("button", { name: /gerar documento com ia/i }),
    )
    await user.click(
      await screen.findByRole("button", { name: /enviar para validação/i }),
    )
    return user
  }

  it("trata 503 (gravado, mas sem notificação) como envio concluído com aviso", async () => {
    const submit = vi.fn().mockRejectedValue(
      new ApiProblemError({
        type: "about:blank",
        title: "Service Unavailable",
        status: 503,
        detail:
          "A alteração do documento foi salva, mas não foi possível enviar a notificação",
      }),
    )
    const { onCompletedNavigation } = renderWizard(submit)

    await generateAndSubmit()

    await waitFor(() =>
      expect(onCompletedNavigation).toHaveBeenCalledWith(
        "Em validação",
        expect.stringMatching(/notificação por e-mail/i),
      ),
    )
  })

  it("recarrega a versão depois de um erro para a nova tentativa não repetir o 409", async () => {
    const submit = vi
      .fn()
      .mockRejectedValueOnce(
        new ApiProblemError({
          type: "about:blank",
          title: "Conflict",
          status: 409,
          detail: "O documento foi alterado; atualize-o antes de salvar",
        }),
      )
      .mockResolvedValue(undefined)
    const { onCompletedNavigation, loadGeneratedDocument } =
      renderWizard(submit)

    const user = await generateAndSubmit()
    expect(
      await screen.findByText(/o documento foi alterado/i),
    ).toBeInTheDocument()
    await waitFor(() => expect(loadGeneratedDocument).toHaveBeenCalledTimes(2))

    await user.click(
      screen.getByRole("button", { name: /enviar para validação/i }),
    )

    await waitFor(() =>
      expect(onCompletedNavigation).toHaveBeenCalledWith("Em validação"),
    )
    expect(submit).toHaveBeenNthCalledWith(1, docId, 2)
    expect(submit).toHaveBeenNthCalledWith(2, docId, 3)
  })
})
