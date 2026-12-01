import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import {
  REFRESH_TOKEN_STORAGE_KEY,
  loginWithPassword,
  logoutSession,
  mapMeResponse,
  restoreSession,
} from "@/lib/api-session"
import {
  ApiProblemError,
  getAccessToken,
  getRefreshToken,
  httpClient,
  setAccessToken,
  setRefreshToken,
  setSessionRefreshHandler,
  toProblemDetails,
} from "@/lib/http-client"
import { mapApiMedia } from "@/modules/media/media-api"
import { createApiMultipartTransport } from "@/modules/media/multipart-upload"

const ME_PAYLOAD = {
  user: {
    id: "user-1",
    name: "Ana Admin",
    email: "ana@escola.dev",
    role: "ADMIN",
    status: "ACTIVE",
    institution_id: "inst-1",
    created_at: "2026-12-01T10:00:00Z",
  },
  institution: {
    id: "inst-1",
    name: "Escola Horizonte",
    institution_type: "ESCOLA",
    cnpj: "11222333000181",
    email: "contato@escola.dev",
    phone: null,
    address: null,
    created_at: "2026-12-01T10:00:00Z",
  },
}

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "x-request-id": "req-abc" },
  })
}

function tokens(suffix: string) {
  return {
    access_token: `access-${suffix}`,
    refresh_token: `refresh-${suffix}`,
    token_type: "bearer",
    expires_in: 900,
  }
}

function pathOf(input: RequestInfo | URL): string {
  return new URL(String(input)).pathname
}

describe("Integração com a API real (FE-18)", () => {
  beforeEach(() => {
    window.sessionStorage.clear()
  })

  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
    setRefreshToken(null)
    setSessionRefreshHandler(null)
    window.sessionStorage.clear()
  })

  it("faz login, guarda o refresh token só na aba e mapeia o perfil de /auth/me", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const path = pathOf(input)
        if (path === "/api/v1/auth/login") return json(tokens("1"))
        if (path === "/api/v1/auth/me") return json(ME_PAYLOAD)
        throw new Error(`rota inesperada ${path}`)
      })

    const session = await loginWithPassword(" ana@escola.dev ", "SenhaForte123")

    expect(session.user.role).toBe("Administrador da instituição")
    expect(session.user.status).toBe("Ativo")
    expect(session.institution).toMatchObject({
      name: "Escola Horizonte",
      type: "Escola",
      phone: "",
    })
    expect(getAccessToken()).toBe("access-1")
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBe(
      "refresh-1",
    )
    expect(window.localStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull()

    const meCall = fetchSpy.mock.calls.find(
      ([input]) => pathOf(input) === "/api/v1/auth/me",
    )
    expect(new Headers(meCall?.[1]?.headers).get("Authorization")).toBe(
      "Bearer access-1",
    )
    const loginCall = fetchSpy.mock.calls[0]
    expect(String(loginCall[0])).toBe("http://localhost:8000/api/v1/auth/login")
  })

  it("devolve 401 de login como erro sem disparar o refresh", async () => {
    let refreshCalls = 0
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = pathOf(input)
      if (path === "/api/v1/auth/refresh") refreshCalls += 1
      return json({ detail: "E-mail ou senha incorretos" }, 401)
    })
    setSessionRefreshHandler(async () => "nunca")

    await expect(
      loginWithPassword("ana@escola.dev", "errada"),
    ).rejects.toMatchObject({
      status: 401,
    })
    expect(refreshCalls).toBe(0)
  })

  it("renova o token uma única vez quando várias requisições recebem 401 juntas", async () => {
    let refreshCalls = 0
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = pathOf(input)
      if (path === "/api/v1/auth/login") return json(tokens("old"))
      if (path === "/api/v1/auth/refresh") {
        refreshCalls += 1
        await new Promise((resolve) => setTimeout(resolve, 5))
        return json(tokens("new"))
      }
      const auth = new Headers(init?.headers).get("Authorization")
      if (path === "/api/v1/auth/me") return json(ME_PAYLOAD)
      return auth === "Bearer access-new"
        ? json({ ok: true })
        : json({ detail: "Token expirado" }, 401)
    })

    await loginWithPassword("ana@escola.dev", "SenhaForte123")
    const results = await Promise.all([
      httpClient.get<{ ok: boolean }>("/api/v1/media"),
      httpClient.get<{ ok: boolean }>("/api/v1/jobs"),
      httpClient.get<{ ok: boolean }>("/api/v1/audit"),
    ])

    expect(results.every((result) => result.ok)).toBe(true)
    expect(refreshCalls).toBe(1)
    expect(getRefreshToken()).toBe("refresh-new")
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBe(
      "refresh-new",
    )
  })

  it("retoma a sessão após recarregar a página a partir do sessionStorage", async () => {
    window.sessionStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, "refresh-saved")
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const path = pathOf(input)
        if (path === "/api/v1/auth/refresh") return json(tokens("restored"))
        if (path === "/api/v1/auth/me") return json(ME_PAYLOAD)
        throw new Error(`rota inesperada ${path}`)
      })

    const session = await restoreSession()

    expect(session?.user.name).toBe("Ana Admin")
    expect(getAccessToken()).toBe("access-restored")
    const refreshBody = JSON.parse(String(fetchSpy.mock.calls[0][1]?.body))
    expect(refreshBody).toEqual({ refresh_token: "refresh-saved" })
  })

  it("descarta a sessão salva quando o refresh token foi revogado", async () => {
    window.sessionStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, "refresh-revogado")
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json({ detail: "Refresh token inválido" }, 401),
    )

    await expect(restoreSession()).resolves.toBeNull()
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull()
    expect(getAccessToken()).toBeNull()
  })

  it("encerra a sessão revogando o refresh token na API e limpando a aba", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const path = pathOf(input)
        if (path === "/api/v1/auth/login") return json(tokens("1"))
        if (path === "/api/v1/auth/me") return json(ME_PAYLOAD)
        return new Response(null, { status: 204 })
      })
    await loginWithPassword("ana@escola.dev", "SenhaForte123")

    await logoutSession()

    const logoutCall = fetchSpy.mock.calls.find(
      ([input]) => pathOf(input) === "/api/v1/auth/logout",
    )
    expect(JSON.parse(String(logoutCall?.[1]?.body))).toEqual({
      refresh_token: "refresh-1",
    })
    expect(new Headers(logoutCall?.[1]?.headers).get("Authorization")).toBe(
      "Bearer access-1",
    )
    expect(getAccessToken()).toBeNull()
    expect(window.sessionStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)).toBeNull()
  })

  it("converte erros de validação do FastAPI (422) em mensagem legível com request_id", () => {
    const problem = toProblemDetails(
      {
        detail: [
          {
            loc: ["body", "administrator", "password"],
            msg: "String too short",
            type: "string_too_short",
          },
        ],
      },
      422,
      "req-422",
    )

    expect(problem.title).toBe("Dados inválidos")
    expect(problem.detail).toBe("administrator.password: String too short")
    expect(problem.errors?.[0]).toMatchObject({
      field: "administrator.password",
    })
    expect(problem.request_id).toBe("req-422")
    expect(new ApiProblemError(problem).message).not.toContain(
      "[object Object]",
    )
  })

  it("mapeia mídias da API para a biblioteca, usando a duração real quando disponível", () => {
    const base = {
      id: "media-1",
      institution_id: "inst-1",
      author_id: "user-1",
      original_filename: "reuniao-conselho.mp4",
      content_type: "video/mp4",
      size_bytes: 1024,
      declared_duration_seconds: 1800,
      created_at: "2026-12-01T10:00:00Z",
    }

    expect(mapApiMedia({ ...base, status: "UPLOADING" })).toMatchObject({
      title: "reuniao-conselho",
      kind: "Vídeo",
      status: "Na fila",
      durationSeconds: 1800,
      uploadedBy: "user-1",
    })
    expect(
      mapApiMedia({ ...base, status: "READY", duration_seconds: 1234.4 }),
    ).toMatchObject({ status: "Pronto", durationSeconds: 1234 })
    expect(
      mapApiMedia({ ...base, status: "FAILED", validation_error: "Sem áudio" }),
    ).toMatchObject({ status: "Falhou", errorMessage: "Sem áudio" })
  })

  it("falha com mensagem clara quando o bucket não expõe o ETag da parte (CORS)", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(null, { status: 200 }),
    )
    const transport = createApiMultipartTransport()
    const onProgress = vi.fn()

    await expect(
      transport.uploadPart({
        mediaId: "media-1",
        uploadId: "upload-1",
        partNumber: 1,
        url: "http://localhost:9000/media-raw/parte-1",
        blob: new Blob(["abc"]),
        byteLength: 3,
        signal: new AbortController().signal,
        onProgress,
      }),
    ).rejects.toThrow(/ETag/)
    expect(onProgress).not.toHaveBeenCalled()
  })
})

describe("mapMeResponse", () => {
  it("trata perfis e status desconhecidos de forma conservadora", () => {
    const session = mapMeResponse({
      ...ME_PAYLOAD,
      user: { ...ME_PAYLOAD.user, role: "OUTRO", status: "INACTIVE" },
      institution: { ...ME_PAYLOAD.institution, institution_type: "OUTRA" },
    })
    expect(session.user.role).toBe("Funcionário")
    expect(session.user.status).toBe("Inativo")
    expect(session.institution.type).toBe("Outra instituição")
  })
})
