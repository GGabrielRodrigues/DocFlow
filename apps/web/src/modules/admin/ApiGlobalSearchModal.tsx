import { useEffect, useMemo, useState } from "react"
import { Icon } from "@/components/Icon"
import { Badge, EmptyState, Modal } from "@/components/ui"
import { ApiProblemError } from "@/lib/http-client"
import { useQuery } from "@/lib/query"
import type { Page } from "@/lib/types"
import type { GlobalSearchScope } from "./GlobalSearchModal"
import {
  type ApiSearchPage,
  SEARCH_DEBOUNCE_MS,
  SEARCH_MAX_LENGTH,
  SEARCH_QUERY_KEY,
  fetchApiSearch,
} from "./search-api"

const SCOPES: GlobalSearchScope[] = [
  "Tudo",
  "Documentos",
  "Mídias",
  "Transcrições",
]

export interface ApiGlobalSearchModalProps {
  onNavigate: (page: Page) => void
  onClose: () => void
}

function describeSearchError(error: unknown): string {
  if (error instanceof ApiProblemError) {
    const suffix = error.requestId ? ` (código: ${error.requestId})` : ""
    return `${error.message}${suffix}`
  }
  return "Não foi possível concluir a busca."
}

/**
 * Busca global pela API real (FE-22): `GET /api/v1/search`, com espera curta
 * após a digitação. O servidor aplica as regras de acesso de cada recurso.
 */
export function ApiGlobalSearchModal({
  onNavigate,
  onClose,
}: ApiGlobalSearchModalProps) {
  const [query, setQuery] = useState("")
  const [debouncedQuery, setDebouncedQuery] = useState("")
  const [scope, setScope] = useState<GlobalSearchScope>("Tudo")

  useEffect(() => {
    const timer = window.setTimeout(
      () => setDebouncedQuery(query.trim()),
      SEARCH_DEBOUNCE_MS,
    )
    return () => window.clearTimeout(timer)
  }, [query])

  // Chave estável entre renderizações: só muda com o termo ou a categoria.
  const searchKey = useMemo(
    () => [...SEARCH_QUERY_KEY, debouncedQuery, scope],
    [debouncedQuery, scope],
  )
  const searchQuery = useQuery<ApiSearchPage>({
    queryKey: searchKey,
    queryFn: () => fetchApiSearch(debouncedQuery, scope),
    enabled: debouncedQuery.length > 0,
  })

  const hasTerm = debouncedQuery.length > 0
  const results = hasTerm ? searchQuery.data : undefined
  const waiting =
    query.trim() !== debouncedQuery || (hasTerm && searchQuery.isLoading)

  const handleSelectPage = (page: Page) => {
    onNavigate(page)
    onClose()
  }

  return (
    <Modal
      eyebrow="BUSCA GLOBAL"
      title="Pesquisar na instituição"
      description="Busque rapidamente em documentos, gravações de mídia e trechos de transcrições."
      onClose={onClose}
    >
      <div className="form-stack">
        <label className="search" style={{ width: "100%" }}>
          <Icon name="search" size={17} />
          <input
            aria-label="Termo de busca global"
            value={query}
            maxLength={SEARCH_MAX_LENGTH}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Digite título, assunto, arquivo, falante ou trecho..."
          />
        </label>

        <div
          className="filter-tabs"
          role="group"
          aria-label="Filtrar resultados da busca global"
        >
          {SCOPES.map((item) => (
            <button
              type="button"
              key={item}
              className={scope === item ? "active" : ""}
              aria-pressed={scope === item}
              onClick={() => setScope(item)}
            >
              {results ? `${item} (${results.counts[item]})` : item}
            </button>
          ))}
        </div>

        <div
          className="global-search-results"
          role="region"
          aria-label="Resultados da busca global"
          aria-busy={waiting}
        >
          {results?.items.map((item) => (
            <button
              type="button"
              key={item.key}
              className="global-search-item"
              onClick={() => handleSelectPage(item.page)}
            >
              <span className="document-row__icon" aria-hidden="true">
                <Icon name={item.icon} />
              </span>
              <div>
                <strong>{item.title}</strong>
                <small>
                  {item.snippet
                    ? `${item.typeLabel} · ${item.snippet}`
                    : item.typeLabel}
                </small>
              </div>
              {item.status ? (
                <Badge status={item.status} />
              ) : (
                <Icon name="arrow" size={16} />
              )}
            </button>
          ))}

          {results && results.total > results.items.length && (
            <p className="empty-line">
              Mostrando {results.items.length} de {results.total} resultados.
              Refine os termos para encontrar o que procura.
            </p>
          )}

          {!hasTerm && !waiting && (
            <EmptyState
              icon="search"
              title="Digite para pesquisar"
              description="A busca considera títulos, conteúdo dos documentos, nomes de arquivo, falantes e trechos de transcrições."
            />
          )}

          {hasTerm && Boolean(searchQuery.error) && (
            <div className="form-alert" role="alert">
              {describeSearchError(searchQuery.error)}
            </div>
          )}

          {results && results.total === 0 && !waiting && (
            <EmptyState
              icon="search"
              title="Nenhum resultado encontrado"
              description="Tente outros termos ou altere a categoria selecionada."
            />
          )}
        </div>
      </div>
    </Modal>
  )
}
