export type AppEnvironment = 'development' | 'staging' | 'production' | 'test'

/**
 * Origem dos dados da aplicação.
 * - `api`: backend real (padrão).
 * - `mock`: `mock-api` em memória, só para testes e modo demonstração local.
 */
export type DataSource = 'api' | 'mock'

export interface PublicEnvConfig {
  /** Origem da API, sem `/api/v1`: os caminhos do contrato já incluem o prefixo. */
  readonly apiBaseUrl: string
  readonly appEnv: AppEnvironment
  readonly dataSource: DataSource
}

const DEFAULT_API_BASE_URL = 'http://localhost:8000'
const CONTRACT_PREFIX = /\/api\/v1$/

function normalizeBaseUrl(rawUrl: string | undefined): string {
  const trimmed = rawUrl?.trim()
  if (!trimmed) return DEFAULT_API_BASE_URL
  // Aceita valores antigos como `http://localhost:8000/api/v1` sem duplicar o prefixo.
  return trimmed.replace(/\/+$/, '').replace(CONTRACT_PREFIX, '')
}

function normalizeAppEnv(rawEnv: string | undefined): AppEnvironment {
  if (rawEnv === 'production' || rawEnv === 'staging' || rawEnv === 'test') {
    return rawEnv
  }
  return 'development'
}

function resolveDataSource(
  rawSource: string | undefined,
  appEnv: AppEnvironment,
  isProductionBuild: boolean,
): DataSource {
  // O build de produção sempre fala com a API real, mesmo que a flag esteja definida.
  if (isProductionBuild) return 'api'
  if (rawSource === 'mock' || rawSource === 'api') return rawSource
  return appEnv === 'test' ? 'mock' : 'api'
}

export function createPublicEnv(
  source: Record<string, string | boolean | undefined> = import.meta.env as Record<
    string,
    string | boolean | undefined
  >,
): PublicEnvConfig {
  const text = (key: string) => {
    const value = source[key]
    return typeof value === 'string' ? value : undefined
  }
  const appEnv = normalizeAppEnv(text('VITE_APP_ENV') || text('MODE'))
  return Object.freeze({
    apiBaseUrl: normalizeBaseUrl(text('VITE_API_BASE_URL')),
    appEnv,
    dataSource: resolveDataSource(text('VITE_DATA_SOURCE'), appEnv, source.PROD === true),
  })
}

export const env: PublicEnvConfig = createPublicEnv()

export const isMockDataSource = (): boolean => env.dataSource === 'mock'
