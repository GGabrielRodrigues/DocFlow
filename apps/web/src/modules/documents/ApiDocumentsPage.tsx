import { useMemo, useState } from "react"
import type {
  DocumentDetail,
  DocumentDiffResponse,
  DocumentReviewResponse,
  DocumentVersionSummary,
} from "@/lib/api-schema.gen"
import { useQuery, useQueryClient } from "@/lib/query"
import type {
  DocumentItem,
  Page,
  TemplateField,
  TemplateFieldFormat,
  User,
} from "@/lib/types"
import {
  DocumentEditorPanel,
  type DocumentDiffData,
  type DocumentReviewData,
  type DocumentReviewFindingItem,
  type DocumentVersionEntry,
  type EditableDocumentData,
  type SaveDocumentEditsInput,
} from "./DocumentEditorPanel"
import { DocumentsPage } from "./DocumentsPage"
import { exportDocumentViaApi, findPendingFieldLabels } from "./document-export"
import { mapApiExtractedFields } from "./document-generation"
import {
  type DocumentExportFormat,
  NOTIFICATION_FAILED_WARNING,
  describeDocumentApiError,
  diffApiDocumentVersions,
  documentQueryKeys,
  fetchApiDocument,
  fetchApiDocumentVersions,
  fetchApiDocuments,
  isSavedButNotificationFailed,
  mapApiDocumentStatus,
  regenerateApiDocumentSection,
  restoreApiDocumentVersion,
  reviewApiDocument,
  submitApiDocumentForValidation,
  updateApiDocument,
} from "./documents-api"

const EMPTY_DOCUMENTS: DocumentItem[] = []

const API_FIELD_FORMATS: Record<string, TemplateFieldFormat> = {
  text: "Texto",
  date: "Data",
  list: "Lista",
}

function mapDetailToEditable(detail: DocumentDetail): EditableDocumentData {
  const templateFields: TemplateField[] = (detail.template_fields ?? []).map(
    (field) => ({
      id: field.key,
      key: field.key,
      label: field.label,
      format: API_FIELD_FORMATS[field.type] ?? "Texto",
      required: field.required,
    }),
  )
  const fields =
    templateFields.length > 0
      ? mapApiExtractedFields(detail, templateFields, {})
      : []
  return {
    id: detail.id,
    title: detail.title,
    status: mapApiDocumentStatus(detail.status),
    versionNumber: detail.current_version_number,
    sections: detail.current_version.sections ?? {},
    updatedAt: detail.updated_at,
    fields,
    // Com o esquema do modelo, só obrigatórios bloqueiam o envio (mesma regra da API).
    pendingRequiredFields:
      fields.length > 0
        ? fields
            .filter(
              (field) =>
                field.required &&
                (field.status === "Pendente" || field.status === "Ambíguo"),
            )
            .map((field) => field.label)
        : findPendingFieldLabels(
            detail.current_version.extracted_fields as Record<string, unknown>,
          ),
  }
}

function mapVersionSummary(item: DocumentVersionSummary): DocumentVersionEntry {
  return {
    versionNumber: item.version_number,
    title: item.title,
    status: mapApiDocumentStatus(item.status),
    changeType: item.change_type,
    changeNote: item.change_note,
    restoredFromVersionNumber: item.restored_from_version_number,
    createdAt: item.created_at,
  }
}

function mapReviewResponse(
  response: DocumentReviewResponse,
): DocumentReviewData {
  return {
    summary: response.summary,
    versionNumber: response.version_number,
    findings: response.findings.map((item) => ({
      category: item.category,
      severity: item.severity,
      location: item.location,
      issue: item.issue,
      suggestion: item.suggestion,
      evidence: item.evidence,
    })),
  }
}

function mapDiffResponse(response: DocumentDiffResponse): DocumentDiffData {
  const changedSections = Object.entries(response.changed_sections ?? {}).map(
    ([key, diff]) => ({
      key,
      before: diff.before,
      after: diff.after,
      unifiedDiff: diff.unified_diff,
    }),
  )
  return {
    fromVersionNumber: response.from_version_number,
    toVersionNumber: response.to_version_number,
    titleBefore: response.title_before,
    titleAfter: response.title_after,
    titleChanged: response.title_diff !== null,
    changedSections,
  }
}

export interface ApiDocumentsPageProps {
  currentUser: User
  users: User[]
  onNavigate: (page: Page) => void
  onNotify: (message: string) => void
}

/**
 * Listagem e editor de documentos conectado à API real (FE-13).
 * Suporta edição de seções, regeneração por seção, revisão automática com
 * aplicação em um clique e histórico de versões com comparação e restauração.
 */
export function ApiDocumentsPage({
  currentUser,
  users,
  onNavigate,
  onNotify,
}: ApiDocumentsPageProps) {
  const queryClient = useQueryClient()
  const [selectedDocumentId, setSelectedDocumentId] = useState<string | null>(
    null,
  )
  const [selectedDetail, setSelectedDetail] =
    useState<EditableDocumentData | null>(null)
  const [versions, setVersions] = useState<DocumentVersionEntry[]>([])
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [detailError, setDetailError] = useState("")

  const listQueryKey = useMemo(
    () => documentQueryKeys.list(currentUser.id),
    [currentUser.id],
  )

  const documentsQuery = useQuery<DocumentItem[]>({
    queryKey: listQueryKey,
    queryFn: () => fetchApiDocuments(currentUser.institutionId),
    initialData: EMPTY_DOCUMENTS,
  })

  const refreshDocumentAndVersions = async (documentId: string) => {
    const [detail, versionList] = await Promise.all([
      fetchApiDocument(documentId),
      fetchApiDocumentVersions(documentId),
    ])
    setSelectedDetail(mapDetailToEditable(detail))
    setVersions(versionList.items.map(mapVersionSummary))
    void queryClient.invalidateQueries({ queryKey: listQueryKey })
  }

  const handleOpenDocument = async (documentId: string) => {
    setSelectedDocumentId(documentId)
    setLoadingDetail(true)
    setDetailError("")
    try {
      await refreshDocumentAndVersions(documentId)
    } catch (error) {
      setDetailError(describeDocumentApiError(error))
    } finally {
      setLoadingDetail(false)
    }
  }

  const handleCloseEditor = () => {
    setSelectedDocumentId(null)
    setSelectedDetail(null)
    setVersions([])
    setDetailError("")
  }

  if (selectedDocumentId && selectedDetail) {
    return (
      <DocumentEditorPanel
        document={selectedDetail}
        versions={versions}
        versionsLoading={loadingDetail}
        onBack={handleCloseEditor}
        onSave={async (input: SaveDocumentEditsInput) => {
          try {
            const updated = await updateApiDocument(selectedDetail.id, {
              expected_version_number: selectedDetail.versionNumber,
              title: input.title,
              sections: input.sections,
              change_note: input.changeNote ?? null,
            })
            setSelectedDetail(mapDetailToEditable(updated))
            const versionList = await fetchApiDocumentVersions(updated.id)
            setVersions(versionList.items.map(mapVersionSummary))
            void queryClient.invalidateQueries({ queryKey: listQueryKey })
            onNotify(
              `Documento salvo (versão v${updated.current_version_number}).`,
            )
          } catch (error) {
            throw new Error(describeDocumentApiError(error))
          }
        }}
        onRegenerateSection={async (sectionKey, instruction) => {
          try {
            const updated = await regenerateApiDocumentSection(
              selectedDetail.id,
              sectionKey,
              selectedDetail.versionNumber,
              instruction,
            )
            setSelectedDetail(mapDetailToEditable(updated))
            const versionList = await fetchApiDocumentVersions(updated.id)
            setVersions(versionList.items.map(mapVersionSummary))
            void queryClient.invalidateQueries({ queryKey: listQueryKey })
            onNotify(
              `Seção regenerada com IA (versão v${updated.current_version_number}).`,
            )
          } catch (error) {
            throw new Error(describeDocumentApiError(error))
          }
        }}
        onRunReview={async () => {
          try {
            const response = await reviewApiDocument(
              selectedDetail.id,
              selectedDetail.versionNumber,
            )
            return mapReviewResponse(response)
          } catch (error) {
            throw new Error(describeDocumentApiError(error))
          }
        }}
        onApplySuggestion={async (
          finding: DocumentReviewFindingItem,
          nextTitle,
          nextSections,
        ) => {
          try {
            const updated = await updateApiDocument(selectedDetail.id, {
              expected_version_number: selectedDetail.versionNumber,
              title: nextTitle,
              sections: nextSections,
              change_note: `Sugestão aplicada em ${finding.location}`,
            })
            setSelectedDetail(mapDetailToEditable(updated))
            const versionList = await fetchApiDocumentVersions(updated.id)
            setVersions(versionList.items.map(mapVersionSummary))
            void queryClient.invalidateQueries({ queryKey: listQueryKey })
            onNotify("Sugestão aplicada e salva em nova versão.")
          } catch (error) {
            throw new Error(describeDocumentApiError(error))
          }
        }}
        onCompareVersions={async (fromVersion, toVersion) => {
          try {
            const response = await diffApiDocumentVersions(
              selectedDetail.id,
              fromVersion,
              toVersion,
            )
            return mapDiffResponse(response)
          } catch (error) {
            throw new Error(describeDocumentApiError(error))
          }
        }}
        onRestoreVersion={async (sourceVersion) => {
          try {
            const updated = await restoreApiDocumentVersion(
              selectedDetail.id,
              sourceVersion,
              selectedDetail.versionNumber,
              `Restauração da versão v${sourceVersion}`,
            )
            setSelectedDetail(mapDetailToEditable(updated))
            const versionList = await fetchApiDocumentVersions(updated.id)
            setVersions(versionList.items.map(mapVersionSummary))
            void queryClient.invalidateQueries({ queryKey: listQueryKey })
            onNotify(
              `Versão v${sourceVersion} restaurada como v${updated.current_version_number}.`,
            )
          } catch (error) {
            throw new Error(describeDocumentApiError(error))
          }
        }}
        onSubmitForValidation={async () => {
          try {
            const updated = await submitApiDocumentForValidation(
              selectedDetail.id,
              selectedDetail.versionNumber,
            )
            setSelectedDetail(mapDetailToEditable(updated))
            void queryClient.invalidateQueries({ queryKey: listQueryKey })
            void queryClient.invalidateQueries({
              queryKey: documentQueryKeys.pendingValidation(currentUser.id),
            })
            onNotify("Documento enviado para validação.")
          } catch (error) {
            // Ressincroniza a versão: sem isso, toda nova tentativa recebe 409.
            await refreshDocumentAndVersions(selectedDetail.id).catch(
              () => undefined,
            )
            if (isSavedButNotificationFailed(error)) {
              void queryClient.invalidateQueries({
                queryKey: documentQueryKeys.pendingValidation(currentUser.id),
              })
              onNotify(
                `Documento enviado para validação. ${NOTIFICATION_FAILED_WARNING}`,
              )
              return
            }
            throw new Error(describeDocumentApiError(error))
          }
        }}
        onExport={async (format: DocumentExportFormat) => {
          try {
            const result = await exportDocumentViaApi(
              selectedDetail.id,
              selectedDetail.title,
              selectedDetail.versionNumber,
              format,
            )
            onNotify(`Exportação concluída: ${result.fileName}`)
          } catch (error) {
            throw new Error(describeDocumentApiError(error))
          }
        }}
      />
    )
  }

  return (
    <DocumentsPage
      documents={documentsQuery.data}
      users={users}
      onNavigate={onNavigate}
      onOpenDocument={handleOpenDocument}
      isLoading={
        loadingDetail ||
        (documentsQuery.isLoading && documentsQuery.data.length === 0)
      }
      loadError={
        detailError ||
        (documentsQuery.error
          ? describeDocumentApiError(documentsQuery.error)
          : undefined)
      }
    />
  )
}
