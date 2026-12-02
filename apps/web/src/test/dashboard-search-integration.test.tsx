import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { ReactNode } from "react"
import { afterEach, describe, expect, it, vi } from "vitest"
import { setAccessToken } from "@/lib/http-client"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { Institution, User } from "@/lib/types"
import { ApiDashboardPage } from "@/modules/admin/ApiDashboardPage"
import { ApiGlobalSearchModal } from "@/modules/admin/ApiGlobalSearchModal"
import { mapDashboardSummary } from "@/modules/admin/dashboard-api"
import {
  SEARCH_PAGE_SIZE,
  buildSearchQuery,
  mapSearchResult,
} from "@/modules/admin/search-api"

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "x-request-id": "req-dash" },
  })
}

function urlOf(input: RequestInfo | URL): URL {
  return new URL(String(input))
}

const USER: User = {
  id: "user-1",
  institutionId: "inst-1",
  name: "Ana Admin",
  email: "ana@escola.dev",
  role: "Administrador da instituição",
  status: "Ativo",
}

const INSTITUTION: Institution = {
  id: "inst-1",
  name: "Escola Municipal Aurora",
  type: "Escola",
  cnpj: "11222333000181",
  email: "contato@escola.dev",
  phone: "",
  address: "",
}

function summaryPayload(overrides: Record<string, unknown> = {}) {
  return {
    documents_by_status: {
      DRAFT: 3,
      IN_VALIDATION: 2,
      APPROVED: 7,
      RETURNED: 1,
    },
    documents_total: 13,
    media_by_status: { READY: 4, PROCESSING: 1 },
    media_total: 5,
    media_processing: 1,
    jobs_in_progress: 2,
    processing_jobs: [
      {
        id: "job-1",
        type: "TRANSCRIPTION",
        state: "PROCESSING",
        progress_percent: 40,
        resource_type: "MEDIA",
        resource_id: "media-1",
        resource_name: "reuniao_conselho.mp4",
        created_at: "2026-12-01T12:00:00Z",
      },
    ],
    recent_activity: [
      {
        id: "log-1",
        action: "document.approved",
        resource_type: "document",
        resource_id: "doc-1",
        user_id: "user-2",
        user_name: "Bruno Funcionário",
        details: { version: 3 },
        created_at: "2026-12-01T12:00:00Z",
      },
    ],
    activity_scope: "institution",
    ...overrides,
  }
}

function searchPayload(items: unknown[], counts = {}) {
  return {
    items,
    total: items.length,
    page: 1,
    page_size: SEARCH_PAGE_SIZE,
    total_pages: items.length ? 1 : 0,
    counts: { document: 0, media: 0, transcript: 0, ...counts },
  }
}

const DOCUMENT_HIT = {
  type: "document",
  id: "doc-1",
  title: "Ata do conselho",
  snippet: "Discussão do orçamento anual",
  status: "IN_VALIDATION",
  media_id: null,
  segment_start_ms: null,
  updated_at: "2026-12-01T12:00:00Z",
}

const TRANSCRIPT_HIT = {
  type: "transcript",
  id: "tr-1",
  title: "reuniao_conselho.mp4",
  snippet: "Aprovado o orçamento escolar",
  status: null,
  media_id: "media-1",
  segment_start_ms: 65_000,
  updated_at: "2026-12-01T11:00:00Z",
}

function withClient(children: ReactNode) {
  return (
    <QueryClientProvider client={new QueryClient()}>
      {children}
    </QueryClientProvider>
  )
}

describe("Dashboard e busca global integrados à API real (FE-22)", () => {
  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it("mapeia o resumo do dashboard para os rótulos da tela", () => {
    const summary = mapDashboardSummary(summaryPayload() as never)

    expect(summary.documentsByStatus).toEqual({
      Rascunho: 3,
      "Em validação": 2,
      Aprovado: 7,
      Devolvido: 1,
    })
    expect(summary.processingJobs).toEqual([
      {
        id: "job-1",
        typeLabel: "Transcrição",
        resourceName: "reuniao_conselho.mp4",
        status: "Em processamento",
        progressPercent: 40,
      },
    ])
    expect(summary.recentActivity[0]).toMatchObject({
      actionLabel: "Documento aprovado",
      detail: "versão: 3",
      userName: "Bruno Funcionário",
    })
  })

  it("mapeia resultados e monta a consulta da busca", () => {
    expect(buildSearchQuery("  orçamento  ", "Tudo")).toEqual({
      q: "orçamento",
      types: undefined,
      page: 1,
      page_size: SEARCH_PAGE_SIZE,
    })
    expect(buildSearchQuery("ata", "Transcrições").types).toBe("transcript")

    expect(mapSearchResult(DOCUMENT_HIT as never)).toMatchObject({
      key: "document-doc-1",
      typeLabel: "Documento",
      status: "Em validação",
      page: "documents",
      icon: "file",
    })
    expect(mapSearchResult(TRANSCRIPT_HIT as never)).toMatchObject({
      typeLabel: "Transcrição",
      snippet: "01:05 · Aprovado o orçamento escolar",
      status: null,
      page: "transcripts",
    })
    expect(
      mapSearchResult({
        ...TRANSCRIPT_HIT,
        type: "media",
        status: "UPLOADING",
        snippet: null,
      } as never),
    ).toMatchObject({ typeLabel: "Mídia", status: "Na fila", page: "media" })
  })

  it("exibe os indicadores do dashboard vindos da API com Bearer", async () => {
    setAccessToken("access-admin")
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const url = urlOf(input)
        if (url.pathname === "/api/v1/dashboard/summary") {
          return json(summaryPayload())
        }
        throw new Error(`rota inesperada ${url.pathname}`)
      })

    render(
      withClient(
        <ApiDashboardPage
          user={USER}
          institution={INSTITUTION}
          onNavigate={() => undefined}
        />,
      ),
    )

    const breakdown = await screen.findByRole("group", {
      name: "Documentos por status",
    })
    expect(await within(breakdown).findByText("07")).toBeInTheDocument()
    expect(within(breakdown).getByText("03")).toBeInTheDocument()
    expect(screen.getByText("13")).toBeInTheDocument()
    expect(screen.getByText("reuniao_conselho.mp4")).toBeInTheDocument()
    expect(screen.getByText("Transcrição · 40%")).toBeInTheDocument()
    expect(screen.getByText("Documento aprovado")).toBeInTheDocument()
    expect(screen.getByText(/Bruno Funcionário/)).toBeInTheDocument()

    const headers = new Headers(fetchSpy.mock.calls[0][1]?.headers)
    expect(headers.get("Authorization")).toBe("Bearer access-admin")
  })

  it("indica quando a atividade é só do próprio usuário", async () => {
    setAccessToken("access-funcionario")
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json(
        summaryPayload({
          activity_scope: "user",
          processing_jobs: [],
          recent_activity: [],
        }),
      ),
    )

    render(
      withClient(
        <ApiDashboardPage
          user={{ ...USER, role: "Funcionário" }}
          institution={INSTITUTION}
          onNavigate={() => undefined}
        />,
      ),
    )

    expect(
      await screen.findByText("Suas ações registradas em auditoria"),
    ).toBeInTheDocument()
    expect(
      screen.getByText("Nenhum processamento em andamento."),
    ).toBeInTheDocument()
    expect(screen.getByText("Seus e em validação")).toBeInTheDocument()
  })

  it("mostra o erro da API com o código da requisição", async () => {
    setAccessToken("access-admin")
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({ title: "Erro interno", detail: "Falha ao consultar." }, 500),
    )

    render(
      withClient(
        <ApiDashboardPage
          user={USER}
          institution={INSTITUTION}
          onNavigate={() => undefined}
        />,
      ),
    )

    expect(await screen.findByRole("alert")).toHaveTextContent("req-dash")
  })

  it("busca na API com categoria, contagens e navegação", async () => {
    setAccessToken("access-admin")
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const url = urlOf(input)
        if (url.pathname !== "/api/v1/search") {
          throw new Error(`rota inesperada ${url.pathname}`)
        }
        const types = url.searchParams.get("types")
        const counts = { document: 1, transcript: 1 }
        if (types === "transcript") {
          return json(searchPayload([TRANSCRIPT_HIT], counts))
        }
        return json(searchPayload([DOCUMENT_HIT, TRANSCRIPT_HIT], counts))
      })
    const onNavigate = vi.fn()
    const onClose = vi.fn()
    const user = userEvent.setup()

    render(
      withClient(
        <ApiGlobalSearchModal onNavigate={onNavigate} onClose={onClose} />,
      ),
    )

    expect(screen.getByText("Digite para pesquisar")).toBeInTheDocument()
    expect(fetchSpy).not.toHaveBeenCalled()

    await user.type(screen.getByLabelText("Termo de busca global"), "orçamento")

    const results = screen.getByRole("region", {
      name: "Resultados da busca global",
    })
    expect(
      await within(results).findByText("Ata do conselho"),
    ).toBeInTheDocument()
    expect(
      within(results).getByText(
        "Transcrição · 01:05 · Aprovado o orçamento escolar",
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("button", { name: "Documentos (1)" }),
    ).toBeInTheDocument()

    // A espera após a digitação evita uma requisição por tecla.
    const searchCalls = () =>
      fetchSpy.mock.calls.filter(
        ([input]) => urlOf(input).pathname === "/api/v1/search",
      )
    expect(searchCalls()).toHaveLength(1)
    const params = urlOf(searchCalls()[0][0]).searchParams
    expect(params.get("q")).toBe("orçamento")
    expect(params.get("types")).toBeNull()
    expect(new Headers(searchCalls()[0][1]?.headers).get("Authorization")).toBe(
      "Bearer access-admin",
    )

    await user.click(screen.getByRole("button", { name: "Transcrições (1)" }))
    await waitFor(() =>
      expect(urlOf(searchCalls().at(-1)![0]).searchParams.get("types")).toBe(
        "transcript",
      ),
    )
    await waitFor(() =>
      expect(within(results).queryByText("Ata do conselho")).toBeNull(),
    )

    await user.click(
      within(results).getByRole("button", { name: /reuniao_conselho\.mp4/ }),
    )
    expect(onNavigate).toHaveBeenCalledWith("transcripts")
    expect(onClose).toHaveBeenCalled()
  })

  it("mostra estado vazio e erro da busca", async () => {
    setAccessToken("access-admin")
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const q = urlOf(input).searchParams.get("q")
      if (q === "falha") {
        return json({ title: "Erro", detail: "Busca indisponível." }, 503)
      }
      return json(searchPayload([]))
    })
    const user = userEvent.setup()

    render(
      withClient(
        <ApiGlobalSearchModal
          onNavigate={() => undefined}
          onClose={() => undefined}
        />,
      ),
    )

    const input = screen.getByLabelText("Termo de busca global")
    await user.type(input, "inexistente")
    expect(
      await screen.findByText("Nenhum resultado encontrado"),
    ).toBeInTheDocument()

    await user.clear(input)
    await user.type(input, "falha")
    expect(await screen.findByRole("alert")).toHaveTextContent("req-dash")
  })
})
