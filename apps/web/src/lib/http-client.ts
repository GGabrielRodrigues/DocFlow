import { env } from "./env"

export interface FieldValidationError {
  field: string
  code: string
  message: string
}

/**
 * RFC 9457 Problem Details payload returned by the DocFlow API (`contracts/docs/contrato-api.md`).
 */
export interface ProblemDetails {
  type: string
  title: string
  status: number
  detail?: string
  instance?: string
  request_id?: string
  errors?: FieldValidationError[]
}

export class ApiProblemError extends Error {
  readonly type: string
  readonly title: string
  readonly status: number
  readonly detail?: string
  readonly instance?: string
  readonly requestId?: string
  readonly errors: FieldValidationError[]

  constructor(problem: ProblemDetails) {
    super(
      problem.detail || problem.title || "Erro ao comunicar com o servidor.",
    )
    this.name = "ApiProblemError"
    this.type = problem.type
    this.title = problem.title
    this.status = problem.status
    this.detail = problem.detail
    this.instance = problem.instance
    this.requestId = problem.request_id
    this.errors = problem.errors ?? []
  }
}

export interface HttpRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown
  params?: Record<string, string | number | boolean | undefined>
  skipAuthRefresh?: boolean
  /** Não dispara o aviso global de erro: quem chama trata a mensagem (ex.: formulário de login). */
  silent?: boolean
  /** `blob` devolve o corpo binário (ex.: exportações que exigem `Authorization`). */
  responseType?: "json" | "blob"
}

export type ErrorListener = (error: ApiProblemError) => void
export type SessionExpiredListener = () => void
export type SessionRefreshHandler = () => Promise<string | null> | string | null

let inMemoryAccessToken: string | null = null
let inMemoryRefreshToken: string | null = null
let refreshHandler: SessionRefreshHandler | null = null
const errorListeners = new Set<ErrorListener>()
const sessionExpiredListeners = new Set<SessionExpiredListener>()

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken
}

export function setRefreshToken(token: string | null): void {
  inMemoryRefreshToken = token
}

export function getRefreshToken(): string | null {
  return inMemoryRefreshToken
}

export function setSessionRefreshHandler(
  handler: SessionRefreshHandler | null,
): void {
  refreshHandler = handler
}

export function onGlobalApiError(listener: ErrorListener): () => void {
  errorListeners.add(listener)
  return () => {
    errorListeners.delete(listener)
  }
}

export function notifyGlobalApiError(error: ApiProblemError): void {
  for (const listener of errorListeners) {
    listener(error)
  }
}

export function onSessionExpired(listener: SessionExpiredListener): () => void {
  sessionExpiredListeners.add(listener)
  return () => {
    sessionExpiredListeners.delete(listener)
  }
}

export function notifySessionExpired(): void {
  inMemoryAccessToken = null
  inMemoryRefreshToken = null
  for (const listener of sessionExpiredListeners) {
    listener()
  }
}

interface FastApiValidationItem {
  loc?: unknown[]
  msg?: string
  type?: string
}

const FALLBACK_ERROR_DETAIL =
  "Ocorreu um erro inesperado ao processar a solicitação."

/**
 * Converte o corpo de erro em RFC 9457. Aceita também o formato padrão do FastAPI
 * (`{"detail": "..."}` ou `{"detail": [{loc, msg, type}]}` nos 422), ainda usado por
 * parte dos endpoints.
 */
export function toProblemDetails(
  payload: unknown,
  status: number,
  requestId: string,
): ProblemDetails {
  if (payload && typeof payload === "object" && "title" in payload) {
    const problem = payload as ProblemDetails
    return { ...problem, request_id: problem.request_id ?? requestId }
  }

  const rawDetail =
    payload && typeof payload === "object" && "detail" in payload
      ? (payload as { detail: unknown }).detail
      : undefined

  let detail = FALLBACK_ERROR_DETAIL
  let errors: FieldValidationError[] | undefined
  if (typeof rawDetail === "string" && rawDetail.trim()) {
    detail = rawDetail
  } else if (Array.isArray(rawDetail)) {
    errors = (rawDetail as FastApiValidationItem[]).map((item) => ({
      field: (item.loc ?? [])
        .filter((part) => part !== "body")
        .map(String)
        .join("."),
      code: item.type ?? "invalid",
      message: item.msg ?? "Valor inválido.",
    }))
    detail =
      errors.length > 0
        ? errors
            .map((error) =>
              error.field ? `${error.field}: ${error.message}` : error.message,
            )
            .join(" ")
        : "Dados inválidos."
  }

  return {
    type: "https://api.docflow.com.br/errors/http-error",
    title: status === 422 ? "Dados inválidos" : `Erro HTTP ${status}`,
    status,
    detail,
    request_id: requestId,
    errors,
  }
}

function buildUrl(
  baseUrl: string,
  path: string,
  params?: Record<string, string | number | boolean | undefined>,
): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`
  const url = new URL(`${baseUrl}${normalizedPath}`)
  if (params) {
    for (const [key, value] of Object.entries(params)) {
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, String(value))
      }
    }
  }
  return url.toString()
}

export async function httpRequest<T>(
  path: string,
  options: HttpRequestOptions = {},
): Promise<T> {
  const {
    body,
    params,
    headers: customHeaders,
    skipAuthRefresh,
    silent,
    responseType = "json",
    ...rest
  } = options
  const requestId = crypto.randomUUID()
  const headers = new Headers(customHeaders)

  headers.set("Accept", "application/json, application/problem+json")
  headers.set("X-Request-ID", requestId)

  if (inMemoryAccessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`)
  }

  let serializedBody: BodyInit | undefined
  if (body !== undefined) {
    if (
      body instanceof FormData ||
      body instanceof Blob ||
      typeof body === "string"
    ) {
      serializedBody = body
    } else {
      headers.set("Content-Type", "application/json; charset=utf-8")
      serializedBody = JSON.stringify(body)
    }
  }

  let response: Response
  try {
    response = await fetch(buildUrl(env.apiBaseUrl, path, params), {
      ...rest,
      headers,
      body: serializedBody,
    })
  } catch {
    const networkError = new ApiProblemError({
      type: "https://api.docflow.com.br/errors/network-error",
      title: "Falha de conexão com a API",
      status: 0,
      detail:
        "Não foi possível conectar ao servidor. Verifique sua conexão e tente novamente.",
      request_id: requestId,
    })
    if (!silent) notifyGlobalApiError(networkError)
    throw networkError
  }

  if (response.status === 401 && !skipAuthRefresh && refreshHandler) {
    const refreshedAccessToken = await Promise.resolve(refreshHandler()).catch(
      () => null,
    )
    if (refreshedAccessToken) {
      return httpRequest<T>(path, {
        ...options,
        skipAuthRefresh: true,
      })
    }
    notifySessionExpired()
  }

  if (response.status === 204) {
    return undefined as T
  }

  if (responseType === "blob" && response.ok) {
    return (await response.blob()) as T
  }

  const contentType = response.headers.get("content-type") ?? ""
  const isJson = contentType.includes("json")
  const payload = isJson ? await response.json().catch(() => null) : null

  if (!response.ok) {
    const responseRequestId = response.headers.get("x-request-id") ?? requestId
    const problem = toProblemDetails(payload, response.status, responseRequestId)
    const apiError = new ApiProblemError(problem)
    if (!silent) notifyGlobalApiError(apiError)
    throw apiError
  }

  return payload as T
}

export const httpClient = {
  get: <T>(
    path: string,
    options?: Omit<HttpRequestOptions, "method" | "body">,
  ) => httpRequest<T>(path, { ...options, method: "GET" }),
  post: <T>(
    path: string,
    body?: unknown,
    options?: Omit<HttpRequestOptions, "method" | "body">,
  ) => httpRequest<T>(path, { ...options, method: "POST", body }),
  put: <T>(
    path: string,
    body?: unknown,
    options?: Omit<HttpRequestOptions, "method" | "body">,
  ) => httpRequest<T>(path, { ...options, method: "PUT", body }),
  patch: <T>(
    path: string,
    body?: unknown,
    options?: Omit<HttpRequestOptions, "method" | "body">,
  ) => httpRequest<T>(path, { ...options, method: "PATCH", body }),
  delete: <T>(
    path: string,
    options?: Omit<HttpRequestOptions, "method" | "body">,
  ) => httpRequest<T>(path, { ...options, method: "DELETE" }),
}
