import { useState } from "react"
import { Icon } from "@/components/Icon"
import {
  Badge,
  Button,
  DataTable,
  EmptyState,
  PageHeader,
} from "@/components/ui"
import { formatDate } from "@/lib/formatters"
import type { DocumentItem, Page, User } from "@/lib/types"
import {
  DocumentEditorPanel,
  type DocumentDiffData,
  type DocumentReviewData,
  type DocumentVersionEntry,
  type EditableDocumentData,
} from "./DocumentEditorPanel"

interface MockVersionSnapshot extends DocumentVersionEntry {
  sections: Record<string, string>
}

export interface DocumentsPageProps {
  documents: DocumentItem[]
  users: User[]
  onNavigate: (page: Page) => void
  onOpenDocument?: (documentId: string) => void
  isLoading?: boolean
  loadError?: string
}

function parseMockSections(doc: DocumentItem): Record<string, string> {
  if (doc.extractedFields && doc.extractedFields.length > 0) {
    const map: Record<string, string> = {}
    for (const field of doc.extractedFields) {
      map[field.key] = field.value || ""
    }
    return map
  }
  return { conteudo: doc.content }
}

export function DocumentsPage({
  documents,
  users,
  onNavigate,
  onOpenDocument,
  isLoading = false,
  loadError,
}: DocumentsPageProps) {
  const [query, setQuery] = useState("")
  const [filter, setFilter] = useState("Todos")
  const [typeFilter, setTypeFilter] = useState("Todos os tipos")

  // Estado do editor local em modo mock (quando `onOpenDocument` não é passado)
  const [mockEditingDoc, setMockEditingDoc] =
    useState<EditableDocumentData | null>(null)
  const [mockVersions, setMockVersions] = useState<MockVersionSnapshot[]>([])

  const openMockEditor = (doc: DocumentItem) => {
    const sections = parseMockSections(doc)
    const initialVersion: MockVersionSnapshot = {
      versionNumber: 1,
      title: doc.title,
      status: doc.status,
      changeType: "CREATED",
      changeNote: "Versão inicial",
      restoredFromVersionNumber: null,
      createdAt: doc.updatedAt,
      sections,
    }
    setMockEditingDoc({
      id: doc.id,
      title: doc.title,
      status: doc.status,
      versionNumber: 1,
      sections,
      updatedAt: doc.updatedAt,
    })
    setMockVersions([initialVersion])
  }

  const appendMockVersion = (
    nextTitle: string,
    nextSections: Record<string, string>,
    changeType: string,
    changeNote: string | null,
    restoredFromVersionNumber: number | null = null,
  ) => {
    if (!mockEditingDoc) return
    const nextNumber = mockEditingDoc.versionNumber + 1
    const now = new Date().toISOString()
    const snapshot: MockVersionSnapshot = {
      versionNumber: nextNumber,
      title: nextTitle,
      status: mockEditingDoc.status,
      changeType,
      changeNote,
      restoredFromVersionNumber,
      createdAt: now,
      sections: nextSections,
    }
    setMockEditingDoc({
      ...mockEditingDoc,
      title: nextTitle,
      sections: nextSections,
      versionNumber: nextNumber,
      updatedAt: now,
    })
    setMockVersions((current) => [snapshot, ...current])
  }

  if (mockEditingDoc && !onOpenDocument) {
    return (
      <DocumentEditorPanel
        document={mockEditingDoc}
        versions={mockVersions}
        onBack={() => {
          setMockEditingDoc(null)
          setMockVersions([])
        }}
        onSave={async (input) => {
          appendMockVersion(
            input.title,
            input.sections,
            "EDITED",
            input.changeNote ?? "Edição manual",
          )
        }}
        onRegenerateSection={async (sectionKey, instruction) => {
          const currentText = mockEditingDoc.sections[sectionKey] ?? ""
          const suffix = instruction?.trim()
            ? ` (revisado conforme instrução: ${instruction.trim()})`
            : " (seção regenerada com clareza institucional)"
          const nextSections = {
            ...mockEditingDoc.sections,
            [sectionKey]: `${currentText}${suffix}`.trim(),
          }
          appendMockVersion(
            mockEditingDoc.title,
            nextSections,
            "SECTION_REGENERATED",
            `Seção ${sectionKey} regenerada`,
          )
        }}
        onRunReview={async (): Promise<DocumentReviewData> => {
          const firstKey = Object.keys(mockEditingDoc.sections)[0] ?? "conteudo"
          const currentText = mockEditingDoc.sections[firstKey] ?? ""
          return {
            summary:
              "Revisão automática concluída com 1 sugestão de clareza e padronização.",
            versionNumber: mockEditingDoc.versionNumber,
            findings: [
              {
                category: "ORTHOGRAPHY",
                severity: "MEDIUM",
                location: firstKey,
                issue:
                  "A redação pode ficar mais formal e direta para registro institucional.",
                suggestion:
                  `${currentText} — Revisado conforme padrão institucional.`.trim(),
                evidence: currentText.slice(0, 140),
              },
            ],
          }
        }}
        onApplySuggestion={async (finding, nextTitle, nextSections) => {
          appendMockVersion(
            nextTitle,
            nextSections,
            "EDITED",
            `Sugestão aplicada em ${finding.location}`,
          )
        }}
        onCompareVersions={async (
          fromVersion,
          toVersion,
        ): Promise<DocumentDiffData> => {
          const fromSnap = mockVersions.find(
            (v) => v.versionNumber === fromVersion,
          )
          const toSnap = mockVersions.find((v) => v.versionNumber === toVersion)
          const allKeys = Array.from(
            new Set([
              ...Object.keys(fromSnap?.sections ?? {}),
              ...Object.keys(toSnap?.sections ?? {}),
            ]),
          )
          const changedSections = allKeys
            .filter(
              (key) =>
                (fromSnap?.sections[key] ?? null) !==
                (toSnap?.sections[key] ?? null),
            )
            .map((key) => ({
              key,
              before: fromSnap?.sections[key] ?? null,
              after: toSnap?.sections[key] ?? null,
              unifiedDiff: "",
            }))
          return {
            fromVersionNumber: fromVersion,
            toVersionNumber: toVersion,
            titleBefore: fromSnap?.title ?? "",
            titleAfter: toSnap?.title ?? "",
            titleChanged: (fromSnap?.title ?? "") !== (toSnap?.title ?? ""),
            changedSections,
          }
        }}
        onRestoreVersion={async (sourceVersion) => {
          const target = mockVersions.find(
            (v) => v.versionNumber === sourceVersion,
          )
          if (!target) return
          appendMockVersion(
            target.title,
            target.sections,
            "RESTORED",
            `Restauração da versão v${sourceVersion}`,
            sourceVersion,
          )
        }}
      />
    )
  }

  const visible = documents.filter((doc) => {
    const matchesStatus = filter === "Todos" || doc.status === filter
    const matchesType =
      typeFilter === "Todos os tipos" || doc.type === typeFilter
    const normalizedQuery = query.trim().toLowerCase()
    const matchesQuery =
      !normalizedQuery ||
      doc.title.toLowerCase().includes(normalizedQuery) ||
      doc.content.toLowerCase().includes(normalizedQuery)
    return matchesStatus && matchesType && matchesQuery
  })

  return (
    <>
      <PageHeader
        eyebrow="DOCUMENTOS"
        title="Documentos da instituição"
        description="Crie, edite, revise e acompanhe versões de todos os documentos administrativos."
        action={
          <Button icon="plus" onClick={() => onNavigate("create")}>
            Novo documento
          </Button>
        }
      />
      <section className="panel">
        {loadError && (
          <div
            className="form-alert"
            role="alert"
            style={{ margin: "16px 20px 0" }}
          >
            {loadError}
          </div>
        )}
        <div className="toolbar">
          <div className="toolbar__controls">
            <label className="search">
              <Icon name="search" size={17} />
              <input
                aria-label="Buscar documentos por título"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Buscar por título..."
              />
            </label>
            <span className="select-wrap">
              <select
                aria-label="Filtrar documentos por tipo"
                className="input toolbar__select"
                value={typeFilter}
                onChange={(event) => setTypeFilter(event.target.value)}
              >
                <option value="Todos os tipos">Todos os tipos</option>
                <option value="Ata">Ata</option>
                <option value="Ofício">Ofício</option>
                <option value="Prestação de contas">Prestação de contas</option>
              </select>
              <Icon name="chevron" size={14} />
            </span>
          </div>
          <div
            className="filter-tabs"
            role="group"
            aria-label="Filtrar documentos por status"
          >
            {["Todos", "Rascunho", "Em validação", "Aprovado", "Devolvido"].map(
              (item) => (
                <button
                  type="button"
                  className={filter === item ? "active" : ""}
                  aria-pressed={filter === item}
                  onClick={() => setFilter(item)}
                  key={item}
                >
                  {item}
                </button>
              ),
            )}
          </div>
        </div>
        {isLoading ? (
          <p className="muted" style={{ padding: "20px" }}>
            Carregando documentos...
          </p>
        ) : (
          <DataTable
            caption="Lista de documentos administrativos da instituição"
            headers={[
              "Documento",
              "Tipo",
              "Responsável",
              "Atualizado",
              "Status",
              "Ações",
            ]}
            hasRows={visible.length > 0}
            emptyState={
              <EmptyState
                title="Nenhum documento encontrado"
                description="Ajuste os filtros ou crie um novo documento."
              />
            }
          >
            {visible.map((doc) => (
              <tr key={doc.id}>
                <td>
                  <strong>{doc.title}</strong>
                </td>
                <td>{doc.type}</td>
                <td>
                  {users.find((item) => item.id === doc.authorId)?.name ||
                    "Usuário"}
                </td>
                <td>{formatDate(doc.updatedAt)}</td>
                <td>
                  <Badge status={doc.status} />
                </td>
                <td>
                  <Button
                    variant="secondary"
                    onClick={() => {
                      if (onOpenDocument) {
                        onOpenDocument(doc.id)
                      } else {
                        openMockEditor(doc)
                      }
                    }}
                  >
                    Abrir editor
                  </Button>
                </td>
              </tr>
            ))}
          </DataTable>
        )}
      </section>
    </>
  )
}

export interface DocumentRowProps {
  doc: DocumentItem
  author?: User
}

export function DocumentRow({ doc, author }: DocumentRowProps) {
  return (
    <div className="document-row">
      <span className="document-row__icon" aria-hidden="true">
        <Icon name="file" />
      </span>
      <span className="document-row__main">
        <strong>{doc.title}</strong>
        <small>
          {doc.type} · {author?.name || "Usuário"}
        </small>
      </span>
      <span className="document-row__date">{formatDate(doc.updatedAt)}</span>
      <Badge status={doc.status} />
    </div>
  )
}
