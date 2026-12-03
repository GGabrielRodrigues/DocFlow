import { useMemo, useRef } from "react"
import { useQuery } from "@/lib/query"
import type {
  DocumentStatus,
  Page,
  Template,
  TemplateField,
  TranscriptItem,
  User,
} from "@/lib/types"
import { fetchApiTemplateVersions } from "@/modules/templates/templates-api"
import {
  fetchApiTranscripts,
  transcriptQueryKeys,
} from "@/modules/transcripts/transcripts-api"
import {
  DocumentFormPage,
  type DocumentWizardApiHandlers,
  type LoadedApiGeneratedDocument,
} from "./DocumentFormPage"
import { mapApiExtractedFields } from "./document-generation"
import {
  cancelGenerationJob,
  completeApiDocumentField,
  describeDocumentApiError,
  fetchApiDocument,
  fetchGenerationJob,
  requestDocumentGeneration,
  submitApiDocumentForValidation,
  updateApiDocument,
} from "./documents-api"

const EMPTY_TRANSCRIPTS: TranscriptItem[] = []

export interface ApiDocumentWizardPageProps {
  templates: Template[]
  user: User
  onNavigate: (page: Page) => void
  onOpenTranscript: (transcriptId: string) => void
  onNotify: (message: string) => void
  pollIntervalMs?: number
}

/**
 * Assistente de geração de documento conectado à API real (FE-12).
 * Carrega transcrições via `GET /api/v1/transcripts`, dispara
 * `POST /api/v1/documents/generate`, acompanha o job via `GET /api/v1/jobs/{id}`,
 * completa campos via `PATCH /api/v1/documents/{id}/fields/{key}` e envia
 * para validação via `POST /api/v1/documents/{id}/submit-validation`.
 */
export function ApiDocumentWizardPage({
  templates,
  user,
  onNavigate,
  onOpenTranscript,
  onNotify,
  pollIntervalMs,
}: ApiDocumentWizardPageProps) {
  const templateFieldsCacheRef = useRef<Record<string, TemplateField[]>>({})

  const transcriptsQuery = useQuery<TranscriptItem[]>({
    queryKey: transcriptQueryKeys.list(user.id),
    queryFn: () => fetchApiTranscripts(user.institutionId),
    initialData: EMPTY_TRANSCRIPTS,
  })

  const transcripts = transcriptsQuery.data

  const transcriptTitlesById = useMemo(() => {
    const map: Record<string, string> = {}
    for (const item of transcripts) {
      map[item.id] = item.title
    }
    return map
  }, [transcripts])

  const resolveTemplateFields = async (
    template: Template,
  ): Promise<TemplateField[]> => {
    const cached = templateFieldsCacheRef.current[template.id]
    if (cached) return cached

    const existing = template.versions?.[template.versions.length - 1]?.fields
    if (existing && existing.length > 0) {
      templateFieldsCacheRef.current[template.id] = existing
      return existing
    }

    try {
      const versions = await fetchApiTemplateVersions(template.id)
      const latest = versions[versions.length - 1]
      const fields = latest?.fields ?? []
      templateFieldsCacheRef.current[template.id] = fields
      return fields
    } catch {
      return []
    }
  }

  const toLoadedDocument = async (
    documentId: string,
    template: Template,
  ): Promise<LoadedApiGeneratedDocument> => {
    const [detail, templateFields] = await Promise.all([
      fetchApiDocument(documentId),
      resolveTemplateFields(template),
    ])
    return {
      documentId: detail.id,
      versionNumber: detail.current_version_number,
      title: detail.title,
      fields: mapApiExtractedFields(
        detail,
        templateFields,
        transcriptTitlesById,
      ),
    }
  }

  const apiHandlers: DocumentWizardApiHandlers = {
    startGeneration: ({ templateId, transcriptIds, extraContext }) =>
      requestDocumentGeneration({ templateId, transcriptIds, extraContext }),
    pollJob: (jobId) => fetchGenerationJob(jobId),
    cancelJob: (jobId) => cancelGenerationJob(jobId),
    loadGeneratedDocument: (documentId, template) =>
      toLoadedDocument(documentId, template),
    completeField: async (
      documentId,
      fieldKey,
      expectedVersionNumber,
      value,
      template,
    ) => {
      const [detail, templateFields] = await Promise.all([
        completeApiDocumentField(
          documentId,
          fieldKey,
          expectedVersionNumber,
          value,
        ),
        resolveTemplateFields(template),
      ])
      onNotify("Campo atualizado no documento.")
      return {
        documentId: detail.id,
        versionNumber: detail.current_version_number,
        title: detail.title,
        fields: mapApiExtractedFields(
          detail,
          templateFields,
          transcriptTitlesById,
        ),
      }
    },
    updateTitle: async (documentId, expectedVersionNumber, title) => {
      const updated = await updateApiDocument(documentId, {
        expected_version_number: expectedVersionNumber,
        title,
      })
      return updated.current_version_number
    },
    submitForValidation: async (documentId, expectedVersionNumber) => {
      await submitApiDocumentForValidation(documentId, expectedVersionNumber)
    },
    onCompletedNavigation: (status: DocumentStatus, warning?: string) => {
      const message =
        status === "Em validação"
          ? "Documento enviado para validação."
          : "Rascunho salvo com sucesso."
      onNotify(warning ? `${message} ${warning}` : message)
      onNavigate("documents")
    },
    pollIntervalMs,
  }

  return (
    <DocumentFormPage
      templates={templates}
      transcripts={transcripts}
      transcriptsLoading={
        transcriptsQuery.isLoading && transcripts.length === 0
      }
      transcriptsError={
        transcriptsQuery.error
          ? describeDocumentApiError(transcriptsQuery.error)
          : undefined
      }
      user={user}
      save={() => undefined}
      onNavigate={onNavigate}
      onOpenTranscript={onOpenTranscript}
      apiHandlers={apiHandlers}
    />
  )
}
