import { docflowTypedApi } from "./api-client"
import type {
  InstitutionMeResponse,
  MeResponse,
  TokenResponse,
  UserMeResponse,
} from "./api-schema.gen"
import {
  getAccessToken,
  getRefreshToken,
  httpRequest,
  onSessionExpired,
  setAccessToken,
  setRefreshToken,
  setSessionRefreshHandler,
} from "./http-client"
import type { Institution, Role, User } from "./types"

/**
 * Sessão real contra a API (FE-18).
 *
 * - Access token só em memória (`http-client`).
 * - Refresh token em memória + `sessionStorage`, para sobreviver ao F5 enquanto a aba
 *   estiver aberta (decisão registrada na FE-18). Não usa `localStorage`: fechar a aba
 *   encerra a sessão.
 * - Um único refresh por vez: várias requisições recebendo 401 juntas compartilham a
 *   mesma renovação.
 */

export const REFRESH_TOKEN_STORAGE_KEY = "docflow.refresh_token"

export interface ApiSession {
  user: User
  institution: Institution
}

function readStoredRefreshToken(): string | null {
  try {
    return window.sessionStorage.getItem(REFRESH_TOKEN_STORAGE_KEY)
  } catch {
    return null
  }
}

function writeStoredRefreshToken(token: string | null): void {
  try {
    if (token) window.sessionStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, token)
    else window.sessionStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY)
  } catch {
    // sessionStorage indisponível (modo privado restrito): a sessão fica só em memória.
  }
}

function storeTokens(tokens: TokenResponse): void {
  setAccessToken(tokens.access_token)
  setRefreshToken(tokens.refresh_token)
  writeStoredRefreshToken(tokens.refresh_token)
}

function clearTokens(): void {
  setAccessToken(null)
  setRefreshToken(null)
  writeStoredRefreshToken(null)
}

onSessionExpired(() => writeStoredRefreshToken(null))

let refreshInFlight: Promise<string | null> | null = null

export function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight
  const refreshToken = getRefreshToken() ?? readStoredRefreshToken()
  if (!refreshToken) return Promise.resolve(null)

  refreshInFlight = httpRequest<TokenResponse>("/api/v1/auth/refresh", {
    method: "POST",
    body: { refresh_token: refreshToken },
    skipAuthRefresh: true,
    silent: true,
  })
    .then((tokens) => {
      storeTokens(tokens)
      return tokens.access_token
    })
    .catch(() => {
      clearTokens()
      return null
    })
    .finally(() => {
      refreshInFlight = null
    })
  return refreshInFlight
}

function installRefreshHandler(): void {
  setSessionRefreshHandler(refreshAccessToken)
}

const ROLE_LABELS: Record<string, Role> = {
  ADMIN: "Administrador da instituição",
  EMPLOYEE: "Funcionário",
}

export function mapApiUser(user: UserMeResponse): User {
  return {
    id: user.id,
    institutionId: user.institution_id,
    name: user.name,
    email: user.email,
    role: ROLE_LABELS[user.role] ?? "Funcionário",
    status: user.status === "ACTIVE" ? "Ativo" : "Inativo",
  }
}

export function mapApiInstitution(institution: InstitutionMeResponse): Institution {
  return {
    id: institution.id,
    name: institution.name,
    type: institution.institution_type === "ESCOLA" ? "Escola" : "Outra instituição",
    cnpj: institution.cnpj,
    email: institution.email,
    phone: institution.phone ?? "",
    address: institution.address ?? "",
  }
}

export function mapMeResponse(me: MeResponse): ApiSession {
  return { user: mapApiUser(me.user), institution: mapApiInstitution(me.institution) }
}

export async function loadCurrentSession(): Promise<ApiSession> {
  return mapMeResponse(await docflowTypedApi.auth.getMe())
}

/** Faz login; erros (401, 403 inativo, 429) sobem como `ApiProblemError` sem aviso global. */
export async function loginWithPassword(
  email: string,
  password: string,
): Promise<ApiSession> {
  const tokens = await httpRequest<TokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: { email: email.trim(), password },
    skipAuthRefresh: true,
    silent: true,
  })
  storeTokens(tokens)
  installRefreshHandler()
  return loadCurrentSession()
}

/** Retoma a sessão após recarregar a página, se houver refresh token na aba. */
export async function restoreSession(): Promise<ApiSession | null> {
  const storedRefreshToken = readStoredRefreshToken()
  if (!storedRefreshToken) return null
  setRefreshToken(storedRefreshToken)
  installRefreshHandler()
  const accessToken = await refreshAccessToken()
  if (!accessToken) return null
  try {
    return await loadCurrentSession()
  } catch {
    clearTokens()
    return null
  }
}

export async function logoutSession(): Promise<void> {
  // Limpa a aba antes de chamar a API: se a página fechar ou recarregar durante a
  // requisição, a sessão já não pode ser retomada.
  const accessToken = getAccessToken()
  const refreshToken = getRefreshToken()
  clearTokens()
  setSessionRefreshHandler(null)
  if (!accessToken || !refreshToken) return
  try {
    await httpRequest<void>("/api/v1/auth/logout", {
      method: "POST",
      body: { refresh_token: refreshToken },
      headers: { Authorization: `Bearer ${accessToken}` },
      skipAuthRefresh: true,
      silent: true,
    })
  } catch {
    // Sair localmente mesmo se a API não responder; o refresh expira sozinho.
  }
}
