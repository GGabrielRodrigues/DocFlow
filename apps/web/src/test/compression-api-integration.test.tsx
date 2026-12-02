import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import type { JobResponse } from "@/lib/api-schema.gen"
import {
  ApiProblemError,
  setAccessToken,
  setSessionRefreshHandler,
} from "@/lib/http-client"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { MediaItem, User } from "@/lib/types"
import { MediaPage } from "@/modules/media/MediaPage"
import {
  mapApiCompressionJob,
  requestApiCompression,
  useApiCompressionJobs,
} from "@/modules/media/compression-api"

const CURRENT_USER: User = {
  id: "user-1",
  institutionId: "inst-1",
  name: "Ana Admin",
  email: "ana@escola.dev",
  role: "Administrador da instituição",
  status: "Ativo",
}

const ORIGINAL: MediaItem = {
  id: "media-1",
  institutionId: "inst-1",
  title: "reuniao",
  fileName: "reuniao.mov",
  kind: "Vídeo",
  mimeType: "video/quicktime",
  durationSeconds: 120,
  sizeBytes: 100 * 1024 * 1024,
  status: "Pronto",
  uploadedBy: "user-1",
  createdAt: "2026-12-01T10:00:00Z",
}

const OUTPUT: MediaItem = {
  ...ORIGINAL,
  id: "media-2",
  title: "reuniao-leve",
  fileName: "reuniao-leve.mp4",
  mimeType: "video/mp4",
  sizeBytes: 25 * 1024 * 1024,
  createdAt: "2026-12-01T10:10:00Z",
}

function job(overrides: Partial<JobResponse> = {}): JobResponse {
  return {
    id: "job-1",
    institution_id: "inst-1",
    type: "VIDEO_COMPRESSION",
    state: "QUEUED",
    progress: 0,
    progress_percent: 0,
    error: null,
    attempts: 1,
    resource_type: "MEDIA",
    resource_id: "media-1",
    celery_task_id: "task-1",
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    compression: { profile: "LIGHT", original_size_bytes: ORIGINAL.sizeBytes },
    ...overrides,
  }
}

const COMPLETED = job({
  state: "COMPLETED",
  progress: 100,
  progress_percent: 100,
  compression: {
    profile: "LIGHT",
    original_size_bytes: ORIGINAL.sizeBytes,
    output_media_id: "media-2",
    output_filename: "reuniao-leve.mp4",
    output_size_bytes: OUTPUT.sizeBytes,
  },
})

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

/** API falsa (mock de `fetch`): a cada `GET /jobs/{id}` o job avança um passo. */
function installFakeApi(
  options: {
    jobs?: JobResponse[]
    steps?: JobResponse[]
    compressResponse?: Response
  } = {},
) {
  const calls: RecordedCall[] = []
  const steps = [...(options.steps ?? [])]
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input))
    const method = (init?.method ?? "GET").toUpperCase()
    const body = typeof init?.body === "string" ? JSON.parse(init.body) : null
    calls.push({
      method,
      path: url.pathname,
      search: url.searchParams,
      headers: new Headers(init?.headers),
      body,
    })
    if (method === "GET" && url.pathname === "/api/v1/jobs") {
      const items = options.jobs ?? []
      return json({ items, total: items.length })
    }
    if (
      method === "POST" &&
      url.pathname === "/api/v1/media/media-1/compress"
    ) {
      return options.compressResponse ?? json(job(), 202)
    }
    if (method === "GET" && url.pathname === "/api/v1/jobs/job-1") {
      return json(steps.length > 1 ? steps.shift() : steps[0])
    }
    if (method === "POST" && url.pathname === "/api/v1/jobs/job-1/cancel") {
      return json(
        job({ state: "CANCELED", progress: 30, progress_percent: 30 }),
      )
    }
    if (method === "POST" && url.pathname === "/api/v1/jobs/job-1/reprocess") {
      return json(job({ attempts: 2 }))
    }
    throw new Error(`rota inesperada ${method} ${url.pathname}`)
  })
  return calls
}

function Harness({
  onNotify,
  resolveMediaUrl,
}: {
  onNotify: (message: string) => void
  resolveMediaUrl: (item: MediaItem) => Promise<string>
}) {
  const [media, setMedia] = useState<MediaItem[]>([ORIGINAL])
  const compression = useApiCompressionJobs({
    enabled: true,
    media,
    onNotify,
  })
  return (
    <MediaPage
      media={media}
      compressionJobs={compression.jobs}
      users={[CURRENT_USER]}
      currentUser={CURRENT_USER}
      pollIntervalMs={20}
      onNavigate={vi.fn()}
      onRequestCompression={compression.request}
      onCancelCompressionJob={compression.cancel}
      onRetryCompressionJob={compression.retry}
      advanceCompressionJobs={compression.advance}
      // A nova mídia aparece na biblioteca quando a compressão conclui.
      onRefresh={() => setMedia([OUTPUT, ORIGINAL])}
      resolveMediaUrl={resolveMediaUrl}
      onNotify={onNotify}
    />
  )
}

function renderHarness(client = new QueryClient()) {
  const onNotify = vi.fn()
  const resolveMediaUrl = vi.fn(
    async (item: MediaItem) => `https://silo.test/${item.fileName}?assinada`,
  )
  render(
    <QueryClientProvider client={client}>
      <Harness onNotify={onNotify} resolveMediaUrl={resolveMediaUrl} />
    </QueryClientProvider>,
  )
  return { onNotify, resolveMediaUrl }
}

describe("Integração da compressão de vídeo com a API (FE-23)", () => {
  beforeEach(() => {
    setAccessToken("access-1")
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
    setSessionRefreshHandler(null)
  })

  it("mapeia o job da API com perfil, tamanhos antes/depois e a nova mídia", () => {
    const mapped = mapApiCompressionJob(COMPLETED, [ORIGINAL])
    expect(mapped).toMatchObject({
      id: "job-1",
      sourceMediaId: "media-1",
      sourceTitle: "reuniao",
      sourceFileName: "reuniao.mov",
      profile: "LIGHT",
      profileLabel: "Reunião – leve",
      originalSizeBytes: ORIGINAL.sizeBytes,
      compressedSizeBytes: OUTPUT.sizeBytes,
      outputMediaId: "media-2",
      outputFileName: "reuniao-leve.mp4",
      status: "Concluído",
      progressPercent: 100,
    })

    const queued = mapApiCompressionJob(
      job({ compression: { profile: "AUDIO_ONLY", original_size_bytes: 10 } }),
      [],
    )
    expect(queued).toMatchObject({
      status: "Na fila",
      profileLabel: "Somente áudio",
      originalSizeBytes: 10,
      compressedSizeBytes: undefined,
      outputMediaId: undefined,
    })
  })

  it("solicita a compressão com perfil e Idempotency-Key", async () => {
    const calls = installFakeApi()
    const created = await requestApiCompression(
      "media-1",
      "HIGH_QUALITY",
      "key-1",
    )
    expect(created.id).toBe("job-1")
    const post = calls.find((call) => call.method === "POST")
    expect(post?.path).toBe("/api/v1/media/media-1/compress")
    expect(post?.body).toEqual({ profile: "HIGH_QUALITY" })
    expect(post?.headers.get("Idempotency-Key")).toBe("key-1")
    expect(post?.headers.get("Authorization")).toBe("Bearer access-1")
  })

  it("solicita, acompanha por polling, mostra o comparativo e baixa a nova mídia", async () => {
    const user = userEvent.setup()
    const calls = installFakeApi({
      steps: [
        job({ state: "PROCESSING", progress: 45, progress_percent: 45 }),
        COMPLETED,
      ],
    })
    const { onNotify, resolveMediaUrl } = renderHarness()
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined)

    await waitFor(() =>
      expect(
        calls.some(
          (call) =>
            call.path === "/api/v1/jobs" &&
            call.search.get("job_type") === "VIDEO_COMPRESSION",
        ),
      ).toBe(true),
    )

    await user.click(
      screen.getByRole("button", { name: /Comprimir vídeo reuniao/i }),
    )
    const dialog = screen.getByRole("dialog", {
      name: "Comprimir gravação de vídeo",
    })
    await user.click(
      within(dialog).getByRole("button", { name: /Iniciar compressão/i }),
    )

    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith(
        "Compressão adicionada à fila. O arquivo original será preservado.",
      ),
    )
    const post = calls.find((call) => call.method === "POST")
    expect(post?.body).toEqual({ profile: "LIGHT" })
    expect(post?.headers.get("Idempotency-Key")).toBeTruthy()
    expect(
      screen.getByRole("heading", { name: "Compressões de vídeo" }),
    ).toBeInTheDocument()

    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith(
        'Compressão concluída: "reuniao (Reunião – leve)" salva como novo arquivo.',
      ),
    )
    expect(
      calls.filter((call) => call.path === "/api/v1/jobs/job-1").length,
    ).toBeGreaterThanOrEqual(2)
    expect(screen.getByText(/-75% · economia de/)).toBeInTheDocument()

    await user.click(
      screen.getByRole("button", {
        name: "Baixar versão comprimida de reuniao",
      }),
    )
    await waitFor(() => expect(click).toHaveBeenCalled())
    expect(resolveMediaUrl).toHaveBeenCalledWith(
      expect.objectContaining({ id: "media-2" }),
      "download",
    )
  })

  it("cancela e reprocessa o job pela API", async () => {
    const user = userEvent.setup()
    const processing = job({
      state: "PROCESSING",
      progress: 30,
      progress_percent: 30,
    })
    const calls = installFakeApi({ jobs: [processing], steps: [processing] })
    const { onNotify } = renderHarness()

    await user.click(
      await screen.findByRole("button", {
        name: "Cancelar compressão de reuniao",
      }),
    )
    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith("Compressão cancelada."),
    )
    expect(
      calls.some((call) => call.path === "/api/v1/jobs/job-1/cancel"),
    ).toBe(true)

    await user.click(
      await screen.findByRole("button", {
        name: "Reprocessar compressão de reuniao",
      }),
    )
    await waitFor(() =>
      expect(onNotify).toHaveBeenCalledWith(
        "Reprocessamento da compressão iniciado.",
      ),
    )
    expect(
      calls.some((call) => call.path === "/api/v1/jobs/job-1/reprocess"),
    ).toBe(true)
  })

  it("encaminha erros da API (RFC 9457) ao tratamento global", async () => {
    const user = userEvent.setup()
    installFakeApi({
      compressResponse: new Response(
        JSON.stringify({
          type: "about:blank",
          title: "Unprocessable Entity",
          status: 422,
          detail: "A mídia não contém vídeo; use o perfil somente áudio",
          request_id: "req-422",
        }),
        {
          status: 422,
          headers: { "content-type": "application/problem+json" },
        },
      ),
    })
    const onError = vi.fn()
    const { onNotify } = renderHarness(new QueryClient({ onError }))

    await user.click(
      screen.getByRole("button", { name: /Comprimir vídeo reuniao/i }),
    )
    await user.click(
      within(
        screen.getByRole("dialog", { name: "Comprimir gravação de vídeo" }),
      ).getByRole("button", { name: /Iniciar compressão/i }),
    )

    await waitFor(() => expect(onError).toHaveBeenCalled())
    const error = onError.mock.calls.at(-1)?.[0]
    expect(error).toBeInstanceOf(ApiProblemError)
    expect((error as ApiProblemError).message).toContain(
      "A mídia não contém vídeo",
    )
    expect(onNotify).not.toHaveBeenCalledWith(
      "Compressão adicionada à fila. O arquivo original será preservado.",
    )
  })
})
