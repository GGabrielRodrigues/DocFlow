import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { setAccessToken } from "@/lib/http-client"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { Institution, User } from "@/lib/types"
import { ApiInstitutionPage, ApiUsersPage } from "@/modules/admin/ApiAdminPages"
import {
  fetchApiUsers,
  saveApiUser,
  updateApiInstitution,
} from "@/modules/admin/admin-api"

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "x-request-id": "req-xyz" },
  })
}

function pathOf(input: RequestInfo | URL): string {
  return new URL(String(input)).pathname
}

function bodyOf(init?: RequestInit): unknown {
  return init?.body ? JSON.parse(String(init.body)) : undefined
}

const API_ADMIN = {
  id: "user-1",
  institution_id: "inst-1",
  name: "Ana Admin",
  email: "ana@escola.dev",
  role: "ADMIN",
  status: "ACTIVE",
  created_at: "2026-12-01T10:00:00Z",
}

const API_EMPLOYEE = {
  ...API_ADMIN,
  id: "user-2",
  name: "Bruno Souza",
  email: "bruno@escola.dev",
  role: "EMPLOYEE",
}

const ADMIN: User = {
  id: "user-1",
  institutionId: "inst-1",
  name: "Ana Admin",
  email: "ana@escola.dev",
  role: "Administrador da instituição",
  status: "Ativo",
}

const API_INSTITUTION = {
  id: "inst-1",
  name: "Escola Horizonte",
  institution_type: "ESCOLA",
  cnpj: "11222333000181",
  email: "contato@escola.dev",
  phone: null,
  address: "Rua A, 1",
  ai_processing_enabled: false,
  allow_author_self_approval: false,
  created_at: "2026-12-01T10:00:00Z",
}

const SESSION_INSTITUTION: Institution = {
  id: "inst-1",
  name: "Escola Horizonte",
  type: "Escola",
  cnpj: "11222333000181",
  email: "contato@escola.dev",
  phone: "",
  address: "Rua A, 1",
}

function renderWithClient(ui: React.ReactElement) {
  return render(
    <QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>,
  )
}

describe("Integração de usuários e instituição com a API (FE-20)", () => {
  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it("lista a equipe percorrendo as páginas de GET /users", async () => {
    const pages: string[] = []
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = new URL(String(input))
      pages.push(url.searchParams.get("page") ?? "")
      expect(url.pathname).toBe("/api/v1/users")
      expect(url.searchParams.get("page_size")).toBe("100")
      const page = Number(url.searchParams.get("page"))
      return json({
        items: page === 1 ? [API_ADMIN] : [API_EMPLOYEE],
        total: 101,
        page,
        page_size: 100,
        total_pages: 2,
      })
    })

    const users = await fetchApiUsers()

    expect(pages).toEqual(["1", "2"])
    expect(users.map((item) => [item.name, item.role, item.status])).toEqual([
      ["Ana Admin", "Administrador da instituição", "Ativo"],
      ["Bruno Souza", "Funcionário", "Ativo"],
    ])
  })

  it("convida por POST /users e edita só os campos alterados por PATCH", async () => {
    const calls: Array<[string, string, unknown]> = []
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push([init?.method ?? "GET", pathOf(input), bodyOf(init)])
      if (init?.method === "POST") return json(API_EMPLOYEE, 201)
      return json({ ...API_EMPLOYEE, role: "ADMIN" })
    })

    const created = await saveApiUser({
      institutionId: "inst-1",
      name: " Bruno Souza ",
      email: "bruno@escola.dev",
      password: "ignorada",
      role: "Funcionário",
      status: "Ativo",
    })
    expect(created.existed).toBe(false)

    const updated = await saveApiUser(
      { ...created.user, role: "Administrador da instituição" },
      created.user,
    )

    expect(updated.user.role).toBe("Administrador da instituição")
    expect(calls).toEqual([
      [
        "POST",
        "/api/v1/users",
        { name: "Bruno Souza", email: "bruno@escola.dev", role: "EMPLOYEE" },
      ],
      ["PATCH", "/api/v1/users/user-2", { role: "ADMIN" }],
    ])
  })

  it("mostra a mensagem do backend ao tentar inativar o último administrador", async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      if (init?.method === "PATCH") {
        expect(bodyOf(init)).toEqual({ status: "INACTIVE" })
        return json(
          {
            detail:
              "A instituição precisa manter pelo menos um administrador ativo",
          },
          422,
        )
      }
      expect(pathOf(input)).toBe("/api/v1/users")
      return json({
        items: [API_ADMIN, API_EMPLOYEE],
        total: 2,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    })

    renderWithClient(<ApiUsersPage currentUser={ADMIN} notify={() => {}} />)

    await user.click(
      await screen.findByRole("button", { name: "Inativar Ana Admin" }),
    )
    await user.click(
      screen.getByRole("button", { name: "Confirmar inativação" }),
    )

    const alert = await screen.findByRole("alert")
    expect(alert).toHaveTextContent(
      "A instituição precisa manter pelo menos um administrador ativo",
    )
    expect(alert).toHaveTextContent("req-xyz")
  })

  it("cria usuário por convite, sem campo de senha", async () => {
    const user = userEvent.setup()
    const notify = vi.fn()
    let created = false
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
      if (init?.method === "POST") {
        created = true
        return json(API_EMPLOYEE, 201)
      }
      return json({
        items: created ? [API_ADMIN, API_EMPLOYEE] : [API_ADMIN],
        total: created ? 2 : 1,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    })

    renderWithClient(<ApiUsersPage currentUser={ADMIN} notify={notify} />)
    await screen.findByText("Ana Admin (Você)")

    await user.click(screen.getByRole("button", { name: /Novo funcionário/i }))
    const dialog = screen.getByRole("dialog", { name: "Novo funcionário" })
    expect(within(dialog).queryByLabelText(/Senha/i)).not.toBeInTheDocument()
    await user.type(
      within(dialog).getByLabelText(/Nome completo/i),
      "Bruno Souza",
    )
    await user.type(
      within(dialog).getByLabelText(/E-mail/i),
      "bruno@escola.dev",
    )
    await user.click(
      within(dialog).getByRole("button", { name: /Cadastrar funcionário/i }),
    )

    expect(await screen.findByText("Bruno Souza")).toBeInTheDocument()
    expect(notify).toHaveBeenCalledWith(
      expect.stringContaining("convite para definir a senha"),
    )
  })

  it("envia só os dados cadastrais editáveis em PATCH /institution", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () =>
        json({ ...API_INSTITUTION, name: "Escola Nova", phone: null }),
      )

    const settings = await updateApiInstitution({
      ...SESSION_INSTITUTION,
      name: " Escola Nova ",
      cnpj: "00000000000000",
      phone: "   ",
    })

    const [input, init] = fetchSpy.mock.calls[0]
    expect(pathOf(input)).toBe("/api/v1/institution")
    expect(init?.method).toBe("PATCH")
    expect(bodyOf(init)).toEqual({
      name: "Escola Nova",
      email: "contato@escola.dev",
      phone: null,
      address: "Rua A, 1",
    })
    expect(settings.institution.name).toBe("Escola Nova")
    expect(settings.institution.cnpj).toBe("11222333000181")
  })

  it("salva os dados da instituição, atualiza a sessão e configura as políticas", async () => {
    const user = userEvent.setup()
    const onInstitutionSaved = vi.fn()
    const calls: Array<[string, string, unknown]> = []
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const method = init?.method ?? "GET"
      const path = pathOf(input)
      calls.push([method, path, bodyOf(init)])
      if (path === "/api/v1/institution" && method === "GET") {
        return json(API_INSTITUTION)
      }
      if (path === "/api/v1/institution") {
        return json({ ...API_INSTITUTION, name: "Escola Horizonte Integral" })
      }
      if (path === "/api/v1/institutions/document-approval-policy") {
        return json({
          institution_id: "inst-1",
          allow_author_self_approval: true,
        })
      }
      if (path === "/api/v1/institutions/ai-processing-consent") {
        return json({ institution_id: "inst-1", enabled: true })
      }
      throw new Error(`rota inesperada ${method} ${path}`)
    })

    renderWithClient(
      <ApiInstitutionPage
        institution={SESSION_INSTITUTION}
        isAdmin
        notify={() => {}}
        onInstitutionSaved={onInstitutionSaved}
      />,
    )

    const selfApproval = await screen.findByRole("checkbox", {
      name: /aprove o próprio documento/i,
    })
    const aiConsent = screen.getByRole("checkbox", { name: /IA em nuvem/i })
    expect(selfApproval).not.toBeChecked()
    expect(aiConsent).not.toBeChecked()

    await user.click(selfApproval)
    await waitFor(() => expect(selfApproval).toBeChecked())
    await user.click(aiConsent)
    await waitFor(() => expect(aiConsent).toBeChecked())

    await user.click(screen.getByRole("button", { name: /Editar dados/i }))
    expect(screen.getByLabelText(/CNPJ/)).toBeDisabled()
    const name = screen.getByLabelText(/Nome da instituição/i)
    await user.clear(name)
    await user.type(name, "Escola Horizonte Integral")
    await user.click(screen.getByRole("button", { name: /Salvar alterações/i }))

    await waitFor(() =>
      expect(onInstitutionSaved).toHaveBeenCalledWith(
        expect.objectContaining({ name: "Escola Horizonte Integral" }),
      ),
    )
    expect(
      screen.getByRole("heading", { name: "Escola Horizonte Integral" }),
    ).toBeInTheDocument()
    expect(calls).toEqual(
      expect.arrayContaining([
        [
          "PATCH",
          "/api/v1/institutions/document-approval-policy",
          { allow_author_self_approval: true },
        ],
        [
          "PATCH",
          "/api/v1/institutions/ai-processing-consent",
          { enabled: true },
        ],
        [
          "PATCH",
          "/api/v1/institution",
          {
            name: "Escola Horizonte Integral",
            email: "contato@escola.dev",
            phone: null,
            address: "Rua A, 1",
          },
        ],
      ]),
    )
  })

  it("mostra o consumo e as cotas da instituição (BE-20)", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({
        ...API_INSTITUTION,
        usage: {
          period_start: "2026-12-01T00:00:00Z",
          period_end: "2027-01-01T00:00:00Z",
          transcription_minutes: {
            used: 600,
            limit: 600,
            unit: "minutes",
            percent_used: 100,
            exceeded: true,
          },
          llm_tokens: {
            used: 1250000,
            limit: 5000000,
            unit: "tokens",
            percent_used: 25,
            exceeded: false,
          },
          storage_bytes: {
            used: 32212254720,
            limit: 107374182400,
            unit: "bytes",
            percent_used: 30,
            exceeded: false,
          },
        },
      }),
    )

    renderWithClient(
      <ApiInstitutionPage
        institution={SESSION_INSTITUTION}
        isAdmin={false}
        notify={() => {}}
        onInstitutionSaved={() => {}}
      />,
    )

    const panel = await screen.findByRole("region", { name: "Consumo e cotas" })
    expect(panel).toHaveTextContent("600 min de 600 min (100%)")
    expect(panel).toHaveTextContent("Cota esgotada")
    expect(panel).toHaveTextContent(
      "1.250.000 tokens de 5.000.000 tokens (25%)",
    )
    expect(panel).toHaveTextContent("30 GB de 100 GB (30%)")
    expect(panel).toHaveTextContent("renova em 01/01/2027")
    expect(
      screen.getByRole("progressbar", { name: "Consumo de transcrição" }),
    ).toHaveAttribute("aria-valuenow", "100")
  })

  it("exibe erro de validação do backend sem fechar o formulário", async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) =>
      init?.method === "PATCH"
        ? json({ detail: "E-mail inválido" }, 422)
        : json(API_INSTITUTION),
    )

    renderWithClient(
      <ApiInstitutionPage
        institution={SESSION_INSTITUTION}
        isAdmin
        notify={() => {}}
        onInstitutionSaved={() => {}}
      />,
    )

    await screen.findByRole("checkbox", { name: /IA em nuvem/i })
    await user.click(screen.getByRole("button", { name: /Editar dados/i }))
    await user.click(screen.getByRole("button", { name: /Salvar alterações/i }))

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "E-mail inválido",
    )
    expect(screen.getByLabelText(/Nome da instituição/i)).toBeInTheDocument()
  })

  it("funcionário vê as políticas, mas não pode alterá-las", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({ ...API_INSTITUTION, ai_processing_enabled: true }),
    )

    renderWithClient(
      <ApiInstitutionPage
        institution={SESSION_INSTITUTION}
        isAdmin={false}
        notify={() => {}}
        onInstitutionSaved={() => {}}
      />,
    )

    const aiConsent = await screen.findByRole("checkbox", {
      name: /IA em nuvem/i,
    })
    expect(aiConsent).toBeChecked()
    expect(aiConsent).toBeDisabled()
    expect(
      screen.queryByRole("button", { name: /Editar dados/i }),
    ).not.toBeInTheDocument()
  })
})
