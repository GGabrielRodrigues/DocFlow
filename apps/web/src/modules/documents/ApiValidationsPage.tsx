import { useMemo } from "react"
import { docflowTypedApi } from "@/lib/api-client"
import { useQuery, useQueryClient } from "@/lib/query"
import type { DocumentItem, User } from "@/lib/types"
import { ValidationsPage } from "./ValidationsPage"
import { exportDocumentViaApi } from "./document-export"
import {
  type DocumentExportFormat,
  approveApiDocument,
  describeDocumentApiError,
  documentQueryKeys,
  fetchApiPendingValidationDocuments,
  returnApiDocument,
} from "./documents-api"

const EMPTY_DOCUMENTS: DocumentItem[] = []

export interface ApiValidationsPageProps {
  currentUser: User
  users: User[]
  isAdmin: boolean
  onNotify: (message: string) => void
  exportPollIntervalMs?: number
}

/**
 * Fila de validação e exportação conectada à API real (FE-14).
 */
export function ApiValidationsPage({
  currentUser,
  users,
  isAdmin,
  onNotify,
  exportPollIntervalMs,
}: ApiValidationsPageProps) {
  const queryClient = useQueryClient()

  const pendingKey = useMemo(
    () => documentQueryKeys.pendingValidation(currentUser.id),
    [currentUser.id],
  )
  const listKey = useMemo(
    () => documentQueryKeys.list(currentUser.id),
    [currentUser.id],
  )
  const policyKey = useMemo(
    () => ["api", "institution", currentUser.institutionId, "approval-policy"],
    [currentUser.institutionId],
  )

  const pendingQuery = useQuery<DocumentItem[]>({
    queryKey: pendingKey,
    queryFn: () =>
      fetchApiPendingValidationDocuments(currentUser.institutionId),
    initialData: EMPTY_DOCUMENTS,
  })

  const policyQuery = useQuery({
    queryKey: policyKey,
    queryFn: () => docflowTypedApi.identity.getDocumentApprovalPolicy(),
  })

  const allowAuthorSelfApproval =
    policyQuery.data?.allow_author_self_approval ?? true

  const refreshQueues = () => {
    void queryClient.invalidateQueries({ queryKey: pendingKey })
    void queryClient.invalidateQueries({ queryKey: listKey })
  }

  return (
    <ValidationsPage
      documents={pendingQuery.data}
      users={users}
      isAdmin={isAdmin}
      currentUser={currentUser}
      allowAuthorSelfApproval={allowAuthorSelfApproval}
      update={() => undefined}
      isLoading={pendingQuery.isLoading && pendingQuery.data.length === 0}
      loadError={
        pendingQuery.error
          ? describeDocumentApiError(pendingQuery.error)
          : undefined
      }
      onApprove={async (doc) => {
        try {
          await approveApiDocument(doc.id, doc.templateVersion ?? 1)
          refreshQueues()
          onNotify("Documento aprovado com sucesso.")
        } catch (error) {
          throw new Error(describeDocumentApiError(error))
        }
      }}
      onReturn={async (doc, justification) => {
        try {
          await returnApiDocument(
            doc.id,
            doc.templateVersion ?? 1,
            justification,
          )
          refreshQueues()
          onNotify("Documento devolvido com justificativa.")
        } catch (error) {
          throw new Error(describeDocumentApiError(error))
        }
      }}
      onExport={async (doc, format: DocumentExportFormat) => {
        try {
          const result = await exportDocumentViaApi(
            doc.id,
            doc.title,
            doc.templateVersion ?? 1,
            format,
            exportPollIntervalMs,
          )
          onNotify(`Exportação concluída: ${result.fileName}`)
        } catch (error) {
          throw new Error(describeDocumentApiError(error))
        }
      }}
    />
  )
}
