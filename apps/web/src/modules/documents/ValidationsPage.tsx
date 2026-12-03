import { useState } from "react"
import { Icon } from "@/components/Icon"
import {
  Badge,
  Button,
  EmptyState,
  PageHeader,
  TextArea,
} from "@/components/ui"
import { formatDate } from "@/lib/formatters"
import type { DocumentItem, DocumentStatus, User } from "@/lib/types"
import { exportDocumentLocalMock } from "./document-export"
import type { DocumentExportFormat } from "./documents-api"

export interface ValidationsPageProps {
  documents: DocumentItem[]
  users: User[]
  isAdmin: boolean
  currentUser?: User
  allowAuthorSelfApproval?: boolean
  update: (id: string, status: DocumentStatus) => void
  onApprove?: (doc: DocumentItem) => Promise<void>
  onReturn?: (doc: DocumentItem, justification: string) => Promise<void>
  onExport?: (doc: DocumentItem, format: DocumentExportFormat) => Promise<void>
  isLoading?: boolean
  loadError?: string
}

export function ValidationsPage({
  documents,
  users,
  isAdmin,
  currentUser,
  allowAuthorSelfApproval = true,
  update,
  onApprove,
  onReturn,
  onExport,
  isLoading = false,
  loadError,
}: ValidationsPageProps) {
  const [returningDocId, setReturningDocId] = useState<string | null>(null)
  const [justification, setJustification] = useState("")
  const [actionError, setActionError] = useState("")
  const [busyKey, setBusyKey] = useState<string | null>(null)

  const pending = documents.filter((doc) => doc.status === "Em validação")

  const canValidate = Boolean(currentUser) || isAdmin

  const handleApprove = async (doc: DocumentItem) => {
    const pendingFields = (doc.extractedFields ?? []).filter(
      (field) =>
        field.required &&
        (field.status === "Pendente" ||
          field.status === "Ambíguo" ||
          !field.value.trim()),
    )
    if (pendingFields.length > 0) {
      const names = pendingFields.map((item) => item.label).join(", ")
      setActionError(
        `Não é possível aprovar com campos obrigatórios pendentes: ${names}.`,
      )
      return
    }
    if (
      currentUser &&
      doc.authorId === currentUser.id &&
      !allowAuthorSelfApproval
    ) {
      setActionError(
        "A política da instituição impede autoaprovação. Outro usuário ativo precisa validar este documento.",
      )
      return
    }

    setActionError("")
    if (onApprove) {
      setBusyKey(`approve:${doc.id}`)
      try {
        await onApprove(doc)
      } catch (error) {
        setActionError(
          error instanceof Error
            ? error.message
            : "Não foi possível aprovar o documento.",
        )
      } finally {
        setBusyKey(null)
      }
      return
    }
    update(doc.id, "Aprovado")
  }

  const handleConfirmReturn = async (doc: DocumentItem) => {
    if (!justification.trim()) {
      setActionError(
        "Informe uma justificativa clara antes de devolver o documento.",
      )
      return
    }
    setActionError("")
    if (onReturn) {
      setBusyKey(`return:${doc.id}`)
      try {
        await onReturn(doc, justification.trim())
        setReturningDocId(null)
        setJustification("")
      } catch (error) {
        setActionError(
          error instanceof Error
            ? error.message
            : "Não foi possível devolver o documento.",
        )
      } finally {
        setBusyKey(null)
      }
      return
    }
    update(doc.id, "Devolvido")
    setReturningDocId(null)
    setJustification("")
  }

  const handleExport = async (
    doc: DocumentItem,
    format: DocumentExportFormat,
  ) => {
    setActionError("")
    if (onExport) {
      setBusyKey(`export:${doc.id}:${format}`)
      try {
        await onExport(doc, format)
      } catch (error) {
        setActionError(
          error instanceof Error
            ? error.message
            : `Não foi possível exportar o documento em ${format}.`,
        )
      } finally {
        setBusyKey(null)
      }
      return
    }
    exportDocumentLocalMock(doc.title, { conteudo: doc.content }, format)
  }

  return (
    <>
      <PageHeader
        eyebrow="VALIDAÇÕES"
        title="Fila de validação"
        description="Analise os documentos encaminhados, aprove, devolva com justificativa ou exporte em DOCX/PDF."
      />
      <section className="panel validation-list">
        {(loadError || actionError) && (
          <div className="form-alert" role="alert">
            {actionError || loadError}
          </div>
        )}

        {isLoading ? (
          <p className="muted" style={{ padding: "20px" }}>
            Carregando documentos aguardando validação...
          </p>
        ) : (
          pending.map((doc) => {
            const isSelfApprovalBlocked = Boolean(
              currentUser &&
                doc.authorId === currentUser.id &&
                !allowAuthorSelfApproval,
            )
            const isReturningThis = returningDocId === doc.id
            const authorName =
              users.find((item) => item.id === doc.authorId)?.name ||
              "Responsável"
            return (
              <div className="validation-card" key={doc.id}>
                <div className="validation-row">
                  <span className="document-row__icon">
                    <Icon name="file" />
                  </span>
                  <div>
                    <strong>{doc.title}</strong>
                    {doc.content && <p>{doc.content}</p>}
                    <small>
                      Enviado por {authorName} · {formatDate(doc.updatedAt)}
                      {doc.templateVersion ? ` · v${doc.templateVersion}` : ""}
                    </small>
                    {isSelfApprovalBlocked && (
                      <small
                        className="field__error"
                        style={{ display: "block", marginTop: "4px" }}
                      >
                        A política da instituição impede autoaprovação. Outro
                        usuário ativo precisa validar este documento.
                      </small>
                    )}
                  </div>
                  <Badge status={doc.status} />
                  <div className="validation-row__actions">
                    <Button
                      variant="secondary"
                      disabled={busyKey !== null}
                      onClick={() => handleExport(doc, "DOCX")}
                    >
                      {busyKey === `export:${doc.id}:DOCX`
                        ? "Exportando..."
                        : "Exportar DOCX"}
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={busyKey !== null}
                      onClick={() => handleExport(doc, "PDF")}
                    >
                      {busyKey === `export:${doc.id}:PDF`
                        ? "Exportando..."
                        : "Exportar PDF"}
                    </Button>
                    {canValidate && (
                      <>
                        <Button
                          variant="secondary"
                          disabled={busyKey !== null}
                          onClick={() => {
                            setReturningDocId(isReturningThis ? null : doc.id)
                            setJustification("")
                            setActionError("")
                          }}
                        >
                          Devolver
                        </Button>
                        <Button
                          disabled={busyKey !== null || isSelfApprovalBlocked}
                          onClick={() => handleApprove(doc)}
                        >
                          {busyKey === `approve:${doc.id}`
                            ? "Aprovando..."
                            : "Aprovar"}
                        </Button>
                      </>
                    )}
                  </div>
                </div>

                {isReturningThis && (
                  <div className="document-regen-box">
                    <TextArea
                      label={`Justificativa da devolução de "${doc.title}"`}
                      value={justification}
                      onChange={(event) => {
                        setJustification(event.target.value)
                        setActionError("")
                      }}
                      placeholder="Descreva os ajustes necessários antes de devolver ao autor..."
                    />
                    <div className="form-actions">
                      <Button
                        variant="secondary"
                        disabled={busyKey !== null}
                        onClick={() => {
                          setReturningDocId(null)
                          setJustification("")
                          setActionError("")
                        }}
                      >
                        Cancelar
                      </Button>
                      <Button
                        disabled={busyKey !== null}
                        onClick={() => handleConfirmReturn(doc)}
                      >
                        {busyKey === `return:${doc.id}`
                          ? "Devolvendo..."
                          : "Confirmar devolução"}
                      </Button>
                    </div>
                  </div>
                )}
              </div>
            )
          })
        )}

        {!isLoading && !pending.length && (
          <EmptyState
            icon="check"
            title="Tudo em dia"
            description="Não há documentos aguardando validação."
          />
        )}
      </section>
    </>
  )
}
