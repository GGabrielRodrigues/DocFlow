import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import type {
  JobResponse,
  MediaResponse,
  SegmentResponse,
  TranscriptSummaryResponse,
} from "@/lib/api-schema.gen"
import {
  ApiProblemError,
  setAccessToken,
  setSessionRefreshHandler,
} from "@/lib/http-client"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { MediaItem, User } from "@/lib/types"
import { mapApiMedia } from "@/modules/media/media-api"
import { ApiTranscriptsPage } from "@/modules/transcripts/ApiTranscriptsPage"
import {
  clearTranscriptsNavigationIntent,
  downloadApiTranscriptExport,
  formatMilliseconds,
  mapApiSegment,
  mapApiTranscriptEdit,
  mapApiTranscriptSummary,
  mapApiTranscriptionJob,
  requestApiTranscription,
  setTranscriptsNavigationIntent,
} from "@/modules/transcripts/transcripts-api"

const CURRENT_USER: User = {
  id: "user-1",
  institutionId: "inst-1",
  name: "Ana Admin",
  email: "ana@escola.dev",
  role: "Administrador da instituição",
  status: "Ativo",
}

const MEDIA: MediaItem[] = [
  {
    id: "media-1",
    institutionId: "inst-1",
    title: "reuniao",
    fileName: "reuniao.mp4",
    kind: "Vídeo",
    mimeType: "video/mp4",
    durationSeconds: 120,
    sizeBytes: 1000,
    status: "Transcrito",
    uploadedBy: "user-1",
    createdAt: "2026-12-01T10:00:00Z",
    latestTranscriptId: "tr-1",
  },
  {
    id: "media-2",
    institutionId: "inst-1",
    title: "conselho",
    fileName: "conselho.mp4",
    kind: "Vídeo",
    mimeType: "video/mp4",
    durationSeconds: 60,
    sizeBytes: 1000,
    status: "Pronto",
    uploadedBy: "user-1",
    createdAt: "2026-12-01T11:00:00Z",
  },
]

const SUMMARY: TranscriptSummaryResponse = {
  id: "tr-1",
  media_id: "media-1",
  media_filename: "reuniao.mp4",
  language: "pt-BR",
  version: 1,
  speakers_count: 2,
  segments_count: 3,
  created_at: "2026-12-01T10:05:00Z",
  updated_at: "2026-12-01T10:06:00Z",
}

function job(overrides: Partial<JobResponse> = {}): JobResponse {
  return {
    id: "job-1",
    institution_id: "inst-1",
    type: "TRANSCRIPTION",
    state: "PROCESSING",
    progress: 40,
    progress_percent: 40,
    error: null,
    attempts: 1,
    resource_type: "MEDIA",
    resource_id: "media-1",
    celery_task_id: null,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:01:00Z",
    ...overrides,
  }
}

function segment(
  id: string,
  startMs: number,
  speakerId: string,
  speakerName: string,
  text: string,
  confidence: number | null = 0.95,
): SegmentResponse {
  return {
    id,
    transcript_id: "tr-1",
    speaker_id: speakerId,
    speaker: { id: speakerId, name: speakerName },
    start_ms: startMs,
    end_ms: startMs + 4000,
    text,
    confidence,
  }
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "x-request-id": "req-1" },
  })
}

interface RecordedCall {
  method: string
  path: string
  search: URLSearchParams
  headers: Headers
  body: unknown
}

/** API falsa em memória para o fluxo de transcrição (mock de `fetch`). */
function installFakeApi(options: { jobs?: JobResponse[] } = {}) {
  const calls: RecordedCall[] = []
  let jobs = options.jobs ?? []
  let speakers = [
    { id: "spk-1", name: "Falante 1" },
    { id: "spk-2", name: "Falante 2" },
  ]
  const segments = [
    segment("seg-1", 0, "spk-1", "Falante 1", "Bom dia a todos."),
    segment("seg-2", 4000, "spk-2", "Falante 2", "Vamos começar.", 0.5),
    segment("seg-3", 8000, "spk-1", "Falante 1", "Primeiro item da pauta."),
  ]
  let version = 1
  const edits: unknown[] = []
  const recordEdit = (action: string, details: Record<string, unknown>) => {
    version += 1
    edits.unshift({
      id: `edit-${version}`,
      transcript_id: "tr-1",
      editor_id: "user-1",
      version,
      action,
      details,
      created_at: "2026-12-01T12:00:00Z",
    })
  }

  const fetchSpy = vi
    .spyOn(globalThis, "fetch")
    .mockImplementation(async (input, init) => {
      const url = new URL(String(input))
      const method = (init?.method ?? "GET").toUpperCase()
      const body =
        typeof init?.body === "string" ? JSON.parse(init.body) : undefined
      calls.push({
        method,
        path: url.pathname,
        search: url.searchParams,
        headers: new Headers(init?.headers),
        body,
      })
      const path = url.pathname

      if (method === "GET" && path === "/api/v1/transcripts") {
        return json({
          items: [{ ...SUMMARY, version }],
          total: 1,
          page: 1,
          page_size: 100,
          total_pages: 1,
        })
      }
      if (method === "GET" && path === "/api/v1/jobs") {
        return json({ items: jobs, total: jobs.length })
      }
      const jobMatch = path.match(/^\/api\/v1\/jobs\/([^/]+)(\/(\w+))?$/)
      if (jobMatch) {
        const [, jobId, , action] = jobMatch
        const current = jobs.find((item) => item.id === jobId)
        if (!current) return json({ detail: "Job não encontrado" }, 404)
        let next = current
        if (method === "GET") {
          next = { ...current, state: "COMPLETED", progress_percent: 100 }
        } else if (action === "cancel") {
          next = { ...current, state: "CANCELED" }
        } else if (action === "reprocess") {
          next = { ...current, state: "QUEUED", attempts: current.attempts + 1 }
        }
        jobs = jobs.map((item) => (item.id === jobId ? next : item))
        return json(next)
      }
      const transcribe = path.match(/^\/api\/v1\/media\/([^/]+)\/transcribe$/)
      if (method === "POST" && transcribe) {
        const created = job({
          id: "job-2",
          state: "QUEUED",
          progress: 0,
          progress_percent: 0,
          resource_id: transcribe[1],
        })
        jobs = [created, ...jobs]
        return json(created, 202)
      }
      if (method === "GET" && path === "/api/v1/media/media-1") {
        return json({ preview_url: "https://silo.test/reuniao.mp4?sig=1" })
      }
      if (method === "GET" && path === "/api/v1/transcripts/tr-1/segments") {
        const page = Number(url.searchParams.get("page") ?? "1")
        // Simula páginas de 2 trechos para exercitar o "carregar mais".
        const items = segments.slice((page - 1) * 2, page * 2)
        return json({
          transcript: {
            id: "tr-1",
            media_id: "media-1",
            language: "pt-BR",
            version,
            speakers,
          },
          items,
          total: segments.length,
          page,
          page_size: 2,
          total_pages: 2,
        })
      }
      if (method === "GET" && path === "/api/v1/transcripts/tr-1/edits") {
        return json({
          transcript_id: "tr-1",
          current_version: version,
          items: edits,
          total: edits.length,
        })
      }
      const segmentMatch = path.match(
        /^\/api\/v1\/transcripts\/tr-1\/segments\/([^/]+)$/,
      )
      if (method === "PATCH" && segmentMatch) {
        const target = segments.find((item) => item.id === segmentMatch[1])
        if (!target) return json({ detail: "Trecho não encontrado" }, 404)
        const payload = body as { text?: string }
        if (payload.text) target.text = payload.text
        recordEdit("transcript.segment_updated", {
          segment_id: target.id,
          changes: { text: { from: "", to: target.text } },
        })
        return json(target)
      }
      const speakerMatch = path.match(
        /^\/api\/v1\/transcripts\/tr-1\/speakers\/([^/]+)(\/merge)?$/,
      )
      if (speakerMatch && method === "PATCH") {
        const payload = body as { name: string }
        const previous = speakers.find((item) => item.id === speakerMatch[1])
        speakers = speakers.map((item) =>
          item.id === speakerMatch[1] ? { ...item, name: payload.name } : item,
        )
        recordEdit("transcript.speaker_renamed", {
          speaker_id: speakerMatch[1],
          name: { from: previous?.name, to: payload.name },
        })
        return json({ id: speakerMatch[1], name: payload.name })
      }
      if (speakerMatch && method === "POST") {
        const payload = body as { target_speaker_id: string }
        const target = speakers.find(
          (item) => item.id === payload.target_speaker_id,
        )
        speakers = speakers.filter((item) => item.id !== speakerMatch[1])
        recordEdit("transcript.speakers_merged", {
          source_speaker_id: speakerMatch[1],
          target_speaker_id: payload.target_speaker_id,
          segment_ids: ["seg-2"],
        })
        return json(target)
      }
      if (method === "GET" && path === "/api/v1/transcripts/tr-1/export") {
        return new Response("WEBVTT\n\n1\n00:00:00.000 --> 00:00:04.000", {
          status: 200,
          headers: { "content-type": "text/vtt" },
        })
      }
      throw new Error(`rota inesperada ${method} ${path}`)
    })

  return { fetchSpy, calls }
}

function renderPage(
  props: Partial<Parameters<typeof ApiTranscriptsPage>[0]> = {},
) {
  const onNotify = vi.fn()
  const onMediaChanged = vi.fn()
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ApiTranscriptsPage
        media={MEDIA}
        users={[CURRENT_USER]}
        currentUser={CURRENT_USER}
        pollIntervalMs={0}
        onNavigate={vi.fn()}
        onNotify={onNotify}
        onMediaChanged={onMediaChanged}
        {...props}
      />
    </QueryClientProvider>,
  )
  return { onNotify, onMediaChanged }
}

describe("Integração da transcrição com a API (FE-19)", () => {
  beforeEach(() => {
    setAccessToken("access-1")
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
    setSessionRefreshHandler(null)
    clearTranscriptsNavigationIntent()
  })

  it("mapeia trechos, resumos, jobs, edições e a transcrição mais recente da mídia", () => {
    expect(formatMilliseconds(3_723_500)).toBe("01:02:03")
    expect(
      mapApiSegment({
        ...segment("seg-x", 61_000, "spk-1", "Marina", "Olá"),
        speaker_id: null,
        speaker: null,
        confidence: null,
      }),
    ).toEqual({
      id: "seg-x",
      speaker: "Sem falante",
      speakerId: null,
      startTime: "00:01:01",
      endTime: "00:01:05",
      text: "Olá",
      confidence: 1,
    })

    const summary = mapApiTranscriptSummary(SUMMARY, "inst-1")
    expect(summary).toMatchObject({
      id: "tr-1",
      title: "reuniao",
      speakersCount: 2,
      segmentsCount: 3,
      segments: [],
    })

    expect(
      mapApiTranscriptionJob(job({ state: "COMPLETED" }), MEDIA, [summary]),
    ).toMatchObject({
      status: "Concluído",
      mediaTitle: "reuniao",
      transcriptId: "tr-1",
      language: "pt-BR",
    })
    expect(
      mapApiTranscriptionJob(
        job({ state: "FAILED", error: "Provedor indisponível" }),
        MEDIA,
        [summary],
      ),
    ).toMatchObject({
      status: "Falhou",
      transcriptId: undefined,
      errorMessage: "Provedor indisponível",
    })

    expect(
      mapApiTranscriptEdit({
        id: "e1",
        transcript_id: "tr-1",
        editor_id: "user-1",
        version: 3,
        action: "transcript.speaker_renamed",
        details: { name: { from: "Falante 1", to: "Marina" } },
        created_at: "2026-12-01T12:00:00Z",
      }).summary,
    ).toBe('Falante renomeado: "Falante 1" → "Marina"')

    const media: MediaResponse = {
      id: "media-1",
      institution_id: "inst-1",
      author_id: "user-1",
      original_filename: "reuniao.mp4",
      content_type: "video/mp4",
      size_bytes: 10,
      declared_duration_seconds: 10,
      status: "READY",
      created_at: "2026-12-01T10:00:00Z",
      latest_transcript_id: "tr-1",
    }
    expect(mapApiMedia(media)).toMatchObject({
      status: "Transcrito",
      latestTranscriptId: "tr-1",
    })
    expect(mapApiMedia({ ...media, latest_transcript_id: null })).toMatchObject(
      { status: "Pronto", latestTranscriptId: undefined },
    )
  })

  it("solicita a transcrição com idioma, nº de falantes e Idempotency-Key, e propaga erros RFC 9457", async () => {
    const { calls } = installFakeApi()

    const created = await requestApiTranscription(
      "media-2",
      { language: "en-US", expectedSpeakers: 3 },
      "chave-1",
    )

    expect(created.state).toBe("QUEUED")
    const post = calls.find((call) => call.method === "POST")
    expect(post?.path).toBe("/api/v1/media/media-2/transcribe")
    expect(post?.body).toEqual({ language: "en-US", expected_speakers: 3 })
    expect(post?.headers.get("Idempotency-Key")).toBe("chave-1")
    expect(post?.headers.get("Authorization")).toBe("Bearer access-1")

    vi.restoreAllMocks()
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json(
        { detail: "Mídia indisponível para transcrição (status: FAILED)" },
        409,
      ),
    )
    const failure = requestApiTranscription("media-2", { language: "pt-BR" })
    await expect(failure).rejects.toBeInstanceOf(ApiProblemError)
    await expect(failure).rejects.toMatchObject({
      status: 409,
      requestId: "req-1",
    })
  })

  it("baixa a exportação autenticada como blob", async () => {
    const { calls } = installFakeApi()
    const createObjectURL = vi.fn<(blob: Blob) => string>(
      () => "blob:transcricao",
    )
    const revokeObjectURL = vi.fn()
    Object.assign(URL, { createObjectURL, revokeObjectURL })
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined)

    const fileName = await downloadApiTranscriptExport(
      { id: "tr-1", title: "Reunião de Maio" },
      "vtt",
    )

    expect(fileName).toBe("reuniao-de-maio.vtt")
    const exportCall = calls.find((call) => call.path.endsWith("/export"))
    expect(exportCall?.search.get("format")).toBe("vtt")
    expect(exportCall?.headers.get("Authorization")).toBe("Bearer access-1")
    expect(createObjectURL).toHaveBeenCalledTimes(1)
    const downloadedBlob = createObjectURL.mock.calls[0]?.[0]
    expect(downloadedBlob?.type).toBe("text/vtt")
    expect(downloadedBlob?.size).toBeGreaterThan(0)
    expect(click).toHaveBeenCalled()
  })

  it("acompanha o job por polling de GET /jobs/{id} e avisa quando conclui", async () => {
    const { calls } = installFakeApi({ jobs: [job()] })
    const { onNotify, onMediaChanged } = renderPage({ pollIntervalMs: 20 })

    expect(await screen.findByText("40% concluído")).toBeInTheDocument()

    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith(
        'Transcrição concluída: "reuniao".',
      ),
    )
    expect(onMediaChanged).toHaveBeenCalled()
    expect(
      calls.some(
        (call) => call.method === "GET" && call.path === "/api/v1/jobs/job-1",
      ),
    ).toBe(true)
    // Após concluir, a lista de transcrições é recarregada para abrir no editor.
    await waitFor(() =>
      expect(
        calls.filter((call) => call.path === "/api/v1/transcripts").length,
      ).toBeGreaterThanOrEqual(2),
    )
    expect(
      await screen.findByRole("button", {
        name: "Abrir transcrição de reuniao",
      }),
    ).toBeInTheDocument()
    const jobsCall = calls.find((call) => call.path === "/api/v1/jobs")
    expect(jobsCall?.search.get("job_type")).toBe("TRANSCRIPTION")
  })

  it("abre a solicitação a partir da mídia, envia idioma e falantes, cancela e reprocessa pelo /jobs", async () => {
    const user = userEvent.setup()
    const { calls } = installFakeApi()
    setTranscriptsNavigationIntent({ requestMediaId: "media-2" })
    const { onNotify } = renderPage()

    const dialog = await screen.findByRole("dialog")
    expect(
      within(dialog).queryByLabelText(/Provedor de IA em nuvem/i),
    ).not.toBeInTheDocument()
    expect(within(dialog).getByLabelText("Gravação de mídia")).toHaveValue(
      "media-2",
    )
    await user.selectOptions(
      within(dialog).getByLabelText("Idioma da gravação"),
      "en-US",
    )
    await user.type(
      within(dialog).getByLabelText("Número esperado de falantes"),
      "3",
    )
    await user.click(
      within(dialog).getByRole("button", { name: /Iniciar transcrição/i }),
    )

    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith(
        "Transcrição solicitada e adicionada à fila (en-US).",
      ),
    )
    const post = calls.find((call) => call.path.endsWith("/transcribe"))
    expect(post?.path).toBe("/api/v1/media/media-2/transcribe")
    expect(post?.body).toEqual({ language: "en-US", expected_speakers: 3 })
    expect(post?.headers.get("Idempotency-Key")).toBeTruthy()

    await user.click(
      await screen.findByRole("button", {
        name: "Cancelar transcrição de conselho",
      }),
    )
    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith("Transcrição cancelada."),
    )
    await user.click(
      await screen.findByRole("button", {
        name: "Reprocessar transcrição de conselho",
      }),
    )
    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith(
        "Reprocessamento da transcrição iniciado.",
      ),
    )
    expect(
      calls.filter((call) => call.method === "POST").map((call) => call.path),
    ).toEqual([
      "/api/v1/media/media-2/transcribe",
      "/api/v1/jobs/job-2/cancel",
      "/api/v1/jobs/job-2/reprocess",
    ])
  })

  it("abre o editor pela mídia: player com URL assinada, trechos paginados, edição, falantes, histórico e exportação", async () => {
    const user = userEvent.setup()
    const { calls } = installFakeApi()
    const createObjectURL = vi.fn(() => "blob:transcricao")
    Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() })
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(
      () => undefined,
    )
    setTranscriptsNavigationIntent({ openTranscriptId: "tr-1" })
    const { onNotify } = renderPage()

    const editor = await screen.findByRole("region", {
      name: "Editor de transcrição: reuniao",
    })
    const player = await within(editor).findByLabelText(
      "Player sincronizado de reuniao",
    )
    await waitFor(() =>
      expect(player).toHaveAttribute(
        "src",
        "https://silo.test/reuniao.mp4?sig=1",
      ),
    )
    expect(
      within(editor).getByText(/2 de 3 trechos carregados/),
    ).toBeInTheDocument()

    // Trechos paginados
    await user.click(
      within(editor).getByRole("button", { name: /Carregar mais trechos/i }),
    )
    expect(
      await within(editor).findByText("Primeiro item da pauta."),
    ).toBeInTheDocument()
    const segmentsCall = calls.filter((call) => call.path.endsWith("/segments"))
    expect(segmentsCall.map((call) => call.search.get("page"))).toEqual([
      "1",
      "2",
    ])
    expect(segmentsCall[0]?.search.get("page_size")).toBe("200")

    // Edição de texto
    await user.click(
      within(editor).getByRole("button", { name: "Editar trecho 00:00:00" }),
    )
    const textArea = within(editor).getByLabelText("Texto do trecho")
    await user.clear(textArea)
    await user.type(textArea, "Bom dia, conselheiros.")
    await user.click(
      within(editor).getByRole("button", { name: /Salvar trecho/i }),
    )
    expect(
      await within(editor).findByText("Bom dia, conselheiros."),
    ).toBeInTheDocument()
    const patch = calls.find((call) => call.path.endsWith("/segments/seg-1"))
    expect(patch?.method).toBe("PATCH")
    expect(patch?.body).toEqual({ text: "Bom dia, conselheiros." })

    // Renomear falante (propaga nos trechos)
    await user.click(
      within(editor).getByRole("button", {
        name: "Renomear falante Falante 1",
      }),
    )
    const nameInput = within(editor).getByLabelText("Novo nome para Falante 1")
    await user.clear(nameInput)
    await user.type(nameInput, "Marina")
    await user.click(within(editor).getByRole("button", { name: "Aplicar" }))
    await waitFor(() =>
      expect(
        within(editor).getByRole("button", { name: "Renomear falante Marina" }),
      ).toBeInTheDocument(),
    )
    expect(
      calls.find((call) => call.path.endsWith("/speakers/spk-1"))?.body,
    ).toEqual({ name: "Marina" })

    // Mesclar falantes
    await user.click(
      within(editor).getByRole("button", { name: "Mesclar falante Falante 2" }),
    )
    expect(within(editor).getByLabelText("Mesclar Falante 2 em")).toHaveValue(
      "Marina",
    )
    await user.click(within(editor).getByRole("button", { name: "Mesclar" }))
    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith('Falantes mesclados em "Marina".'),
    )
    expect(
      calls.find((call) => call.path.endsWith("/speakers/spk-2/merge"))?.body,
    ).toEqual({ target_speaker_id: "spk-1" })
    expect(
      within(editor).queryByRole("button", {
        name: "Renomear falante Falante 2",
      }),
    ).not.toBeInTheDocument()

    // Histórico de edições
    const history = within(editor).getByRole("region", {
      name: "Histórico de edições",
    })
    await waitFor(() =>
      expect(
        within(history).getByText(/Falantes mesclados \(1 trechos/),
      ).toBeInTheDocument(),
    )
    expect(within(history).getByText(/Trecho editado/)).toBeInTheDocument()
    expect(within(history).getAllByText(/Ana Admin/).length).toBe(3)

    // Exportação pelo servidor
    await user.click(
      within(editor).getByRole("button", { name: /Exportar VTT/i }),
    )
    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith(
        'Transcrição exportada: "reuniao.vtt".',
      ),
    )
    const exportCall = calls.find((call) => call.path.endsWith("/export"))
    expect(exportCall?.search.get("format")).toBe("vtt")
    expect(exportCall?.headers.get("Authorization")).toBe("Bearer access-1")
  })
})
