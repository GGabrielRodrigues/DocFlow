import { type SearchQuery, docflowTypedApi } from "@/lib/api-client"
import type { SearchResultItem } from "@/lib/api-schema.gen"
import type { DocumentStatus, MediaStatus, Page } from "@/lib/types"
import { mediaStatusLabel } from "@/modules/media/media-api"
import type { GlobalSearchScope } from "./GlobalSearchModal"

/**
 * Busca global pela API real (FE-22): `GET /api/v1/search`.
 *
 * O servidor aplica as regras de acesso de cada recurso e casa cada termo por
 * prefixo; a ordenação é dos mais recentes para os mais antigos.
 */

export const SEARCH_QUERY_KEY = ["api", "search"] as const

export const SEARCH_PAGE_SIZE = 20

/** A API aceita `q` com até 200 caracteres. */
export const SEARCH_MAX_LENGTH = 200

/** Espera após a última tecla antes de consultar a API. */
export const SEARCH_DEBOUNCE_MS = 250

const SCOPE_TYPES: Record<GlobalSearchScope, string | undefined> = {
  Tudo: undefined,
  Documentos: "document",
  Mídias: "media",
  Transcrições: "transcript",
}

const DOCUMENT_STATUS_LABELS: Record<string, DocumentStatus> = {
  DRAFT: "Rascunho",
  IN_VALIDATION: "Em validação",
  APPROVED: "Aprovado",
  RETURNED: "Devolvido",
}

const TYPE_LABELS: Record<SearchResultItem["type"], string> = {
  document: "Documento",
  media: "Mídia",
  transcript: "Transcrição",
}

const TYPE_PAGES: Record<SearchResultItem["type"], Page> = {
  document: "documents",
  media: "media",
  transcript: "transcripts",
}

const TYPE_ICONS: Record<SearchResultItem["type"], "file" | "video" | "mic"> = {
  document: "file",
  media: "video",
  transcript: "mic",
}

export interface ApiSearchResult {
  key: string
  id: string
  title: string
  typeLabel: string
  snippet: string | null
  status: DocumentStatus | MediaStatus | null
  icon: "file" | "video" | "mic"
  page: Page
}

export interface ApiSearchPage {
  items: ApiSearchResult[]
  total: number
  counts: Record<GlobalSearchScope, number>
}

function formatOffset(milliseconds: number): string {
  const totalSeconds = Math.floor(milliseconds / 1000)
  const minutes = Math.floor(totalSeconds / 60)
  const seconds = totalSeconds % 60
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`
}

export function mapSearchResult(item: SearchResultItem): ApiSearchResult {
  let status: ApiSearchResult["status"] = null
  if (item.type === "document" && item.status) {
    status = DOCUMENT_STATUS_LABELS[item.status] ?? null
  } else if (item.type === "media" && item.status) {
    status = mediaStatusLabel(item.status)
  }
  const snippet =
    item.type === "transcript" &&
    item.snippet &&
    item.segment_start_ms !== null &&
    item.segment_start_ms !== undefined
      ? `${formatOffset(item.segment_start_ms)} · ${item.snippet}`
      : (item.snippet ?? null)
  return {
    key: `${item.type}-${item.id}`,
    id: item.id,
    title: item.title,
    typeLabel: TYPE_LABELS[item.type],
    snippet,
    status,
    icon: TYPE_ICONS[item.type],
    page: TYPE_PAGES[item.type],
  }
}

export function buildSearchQuery(
  term: string,
  scope: GlobalSearchScope,
  page = 1,
): SearchQuery {
  return {
    q: term.trim().slice(0, SEARCH_MAX_LENGTH),
    types: SCOPE_TYPES[scope],
    page,
    page_size: SEARCH_PAGE_SIZE,
  }
}

export async function fetchApiSearch(
  term: string,
  scope: GlobalSearchScope,
): Promise<ApiSearchPage> {
  const response = await docflowTypedApi.search.search(
    buildSearchQuery(term, scope),
  )
  const { document, media, transcript } = response.counts
  return {
    items: response.items.map(mapSearchResult),
    total: response.total,
    counts: {
      Tudo: document + media + transcript,
      Documentos: document,
      Mídias: media,
      Transcrições: transcript,
    },
  }
}
