import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { setAccessToken } from "@/lib/http-client"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import { ApiAuditPage } from "@/modules/admin/ApiAuditPage"
import {
  AUDIT_PAGE_SIZE,
  buildAuditQuery,
  describeAuditDetails,
  mapApiAuditLog,
  periodStartDate,
} from "@/modules/admin/audit-api"

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "x-request-id": "req-aud" },
  })
}

function urlOf(input: RequestInfo | URL): URL {
  return new URL(String(input))
}

const USERS_PAYLOAD = {
  items: [
    {
      id: "user-1",
      institution_id: "inst-1",
      name: "Ana Admin",
      email: "ana@escola.dev",
      role: "ADMIN",
      status: "ACTIVE",
      created_at: "2026-12-01T10:00:00Z",
    },
    {
      id: "user-2",
      institution_id: "inst-1",
      name: "Bruno Funcionário",
      email: "bruno@escola.dev",
      role: "EMPLOYEE",
      status: "ACTIVE",
      created_at: "2026-12-01T10:00:00Z",
    },
  ],
  total: 2,
  page: 1,
  page_size: 100,
  total_pages: 1,
}

function auditLog(overrides: Record<string, unknown> = {}) {
  return {
    id: "log-1",
    institution_id: "inst-1",
    user_id: "user-2",
    action: "document.approved",
    resource_type: "document",
    resource_id: "doc-1",
    details: { version: 3 },
    ip_address: "127.0.0.1",
    created_at: "2026-12-01T12:00:00Z",
    ...overrides,
  }
}

function auditPage(items: unknown[], page = 1, total = items.length) {
  return {
    items,
    total,
    page,
    page_size: AUDIT_PAGE_SIZE,
    total_pages: Math.ceil(total / AUDIT_PAGE_SIZE),
  }
}

function renderPage() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <ApiAuditPage />
    </QueryClientProvider>,
  )
}

describe("Auditoria integrada à API real (FE-22)", () => {
  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it("mapeia ação, categoria e detalhes do backend para os rótulos da tela", () => {
    expect(mapApiAuditLog(auditLog())).toEqual({
      id: "log-1",
      userId: "user-2",
      action: "document.approved",
      actionLabel: "Documento aprovado",
      category: "Documento",
      detail: "versão: 3",
      date: "2026-12-01T12:00:00Z",
    })

    const userCreated = mapApiAuditLog(
      auditLog({
        action: "user_create",
        resource_type: "user",
        user_id: null,
        details: { email: "c@escola.dev", role: "EMPLOYEE", user_id: "u-9" },
      }),
    )
    expect(userCreated).toMatchObject({
      userId: null,
      actionLabel: "Usuário criado",
      category: "Instituição e Equipe",
      detail: "e-mail: c@escola.dev · perfil: Funcionário",
    })

    expect(
      mapApiAuditLog(
        auditLog({
          action: "transcript.speaker_renamed",
          resource_type: "transcript",
        }),
      ).category,
    ).toBe("Mídia")
    expect(
      mapApiAuditLog(auditLog({ action: "login", resource_type: "x" }))
        .category,
    ).toBe("Autenticação")

    // Ação desconhecida: mostra o valor bruto em vez de inventar um rótulo.
    const unknown = mapApiAuditLog(
      auditLog({
        action: "billing.charged",
        resource_type: "invoice",
        details: {},
      }),
    )
    expect(unknown).toMatchObject({
      actionLabel: "billing.charged",
      category: "Outros",
      detail: "—",
    })
    expect(describeAuditDetails({ enabled: false })).toBe("ativado: não")
  })

  it("monta a consulta só com os parâmetros que a API aceita", () => {
    const now = new Date("2026-12-10T15:30:00Z")
    expect(
      buildAuditQuery(
        { action: "", resourceType: "", userId: "", period: "Todo o período" },
        1,
        now,
      ),
    ).toEqual({
      page: 1,
      page_size: AUDIT_PAGE_SIZE,
      action: undefined,
      resource_type: undefined,
      user_id: undefined,
      start_date: undefined,
    })
    expect(
      buildAuditQuery(
        {
          action: "document.returned",
          resourceType: "document",
          userId: "user-2",
          period: "Últimos 7 dias",
        },
        3,
        now,
      ),
    ).toMatchObject({
      page: 3,
      action: "document.returned",
      resource_type: "document",
      user_id: "user-2",
      start_date: "2026-12-03T15:30:00.000Z",
    })
    const today = new Date(periodStartDate("Hoje", now) as string)
    expect(today.getHours()).toBe(0)
    expect(today.getMinutes()).toBe(0)
  })

  it("lista pela API com Bearer, filtra e pagina no servidor", async () => {
    setAccessToken("access-admin")
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const url = urlOf(input)
        if (url.pathname === "/api/v1/users") return json(USERS_PAYLOAD)
        if (url.pathname === "/api/v1/audit") {
          const page = Number(url.searchParams.get("page"))
          return json(
            auditPage(
              [auditLog({ id: `log-p${page}` })],
              page,
              AUDIT_PAGE_SIZE + 1,
            ),
          )
        }
        throw new Error(`rota inesperada ${url.pathname}`)
      })
    const user = userEvent.setup()
    renderPage()

    const table = await screen.findByRole("region", {
      name: "Histórico de auditoria da instituição",
    })
    expect(
      await within(table).findByText("Bruno Funcionário"),
    ).toBeInTheDocument()
    expect(within(table).getByText("Documento aprovado")).toBeInTheDocument()
    expect(within(table).getByText("versão: 3")).toBeInTheDocument()
    expect(
      screen.getByText(/Trilha de auditoria imutável/i),
    ).toBeInTheDocument()
    // A API não faz busca textual: em modo API a busca livre não aparece.
    expect(screen.queryByLabelText("Buscar eventos de auditoria")).toBeNull()

    const auditCalls = () =>
      fetchSpy.mock.calls.filter(
        ([input]) => urlOf(input).pathname === "/api/v1/audit",
      )
    const firstCall = auditCalls()[0]
    expect(urlOf(firstCall[0]).searchParams.get("page_size")).toBe(
      String(AUDIT_PAGE_SIZE),
    )
    const headers = new Headers(firstCall[1]?.headers)
    expect(headers.get("Authorization")).toBe("Bearer access-admin")
    expect(headers.get("X-Institution-ID")).toBeNull()

    await user.click(screen.getByRole("button", { name: "Próxima" }))
    await waitFor(() =>
      expect(urlOf(auditCalls().at(-1)![0]).searchParams.get("page")).toBe("2"),
    )
    expect(await screen.findByText("Página 2 de 2")).toBeInTheDocument()

    await user.selectOptions(
      screen.getByLabelText("Filtrar auditoria por usuário"),
      "user-2",
    )
    await user.selectOptions(
      screen.getByLabelText("Filtrar auditoria por categoria"),
      "document",
    )
    await user.selectOptions(
      screen.getByLabelText("Filtrar auditoria por ação"),
      "document.approved",
    )
    await user.selectOptions(
      screen.getByLabelText("Filtrar auditoria por período"),
      "Últimos 30 dias",
    )

    await waitFor(() => {
      const params = urlOf(auditCalls().at(-1)![0]).searchParams
      expect(params.get("page")).toBe("1")
      expect(params.get("user_id")).toBe("user-2")
      expect(params.get("resource_type")).toBe("document")
      expect(params.get("action")).toBe("document.approved")
      expect(params.get("start_date")).toMatch(/^\d{4}-\d{2}-\d{2}T/)
    })
  })

  it("exibe a mensagem de acesso restrito quando a API devolve 403", async () => {
    setAccessToken("access-funcionario")
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = urlOf(input)
      if (url.pathname === "/api/v1/users") return json(USERS_PAYLOAD)
      return json({ detail: "Acesso restrito a administradores." }, 403)
    })
    renderPage()

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Apenas o administrador da instituição pode consultar a auditoria.",
    )
  })
})
