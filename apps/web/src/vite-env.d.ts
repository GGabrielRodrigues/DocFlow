/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Origem da API (ex.: http://localhost:8000), sem o prefixo /api/v1. */
  readonly VITE_API_BASE_URL?: string
  readonly VITE_APP_ENV?: "development" | "staging" | "production" | "test"
  /** "api" (padrão) ou "mock" (testes/demonstração local; ignorado no build de produção). */
  readonly VITE_DATA_SOURCE?: "api" | "mock"
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
