import { useEffect, useState } from "react"
import { Icon } from "@/components/Icon"
import { Button, Field, SelectField } from "@/components/ui"
import type {
  DataSubjectRequestResponse,
  DataSubjectRequestType,
} from "@/lib/api-schema.gen"
import { formatDate } from "@/lib/formatters"
import type { User } from "@/lib/types"
import {
  RETENTION_MAX_DAYS,
  RETENTION_MIN_DAYS,
  describeApiError,
} from "./admin-api"

export interface InstitutionPrivacyConfig {
  retentionDays: number
  teamUsers: User[]
  saveRetention: (retentionDays: number) => Promise<unknown>
  submitDataSubjectRequest: (
    requestType: DataSubjectRequestType,
    subjectUserId: string,
  ) => Promise<DataSubjectRequestResponse>
}

export interface PrivacyPanelProps {
  privacy: InstitutionPrivacyConfig
  isAdmin: boolean
}

function downloadJsonReport(
  payload: DataSubjectRequestResponse,
  subjectUserId: string,
): void {
  if (
    typeof document === "undefined" ||
    typeof URL === "undefined" ||
    typeof URL.createObjectURL !== "function"
  ) {
    return
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], {
    type: "application/json",
  })
  const url = URL.createObjectURL(blob)
  const link = document.createElement("a")
  link.href = url
  link.download = `lgpd-export-${subjectUserId}.json`
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  URL.revokeObjectURL(url)
}

export function PrivacyPanel({ privacy, isAdmin }: PrivacyPanelProps) {
  const [retentionInput, setRetentionInput] = useState(
    String(privacy.retentionDays),
  )
  const [savingRetention, setSavingRetention] = useState(false)
  const [retentionError, setRetentionError] = useState("")

  const [subjectUserId, setSubjectUserId] = useState(
    privacy.teamUsers[0]?.id ?? "",
  )
  const [requestType, setRequestType] =
    useState<DataSubjectRequestType>("EXPORT")
  const [confirmErasure, setConfirmErasure] = useState(false)
  const [submittingLgpd, setSubmittingLgpd] = useState(false)
  const [lgpdError, setLgpdError] = useState("")
  const [lastResult, setLastResult] =
    useState<DataSubjectRequestResponse | null>(null)

  useEffect(() => {
    setRetentionInput(String(privacy.retentionDays))
  }, [privacy.retentionDays])

  useEffect(() => {
    if (!subjectUserId && privacy.teamUsers[0]) {
      setSubjectUserId(privacy.teamUsers[0].id)
    }
  }, [privacy.teamUsers, subjectUserId])

  const handleSaveRetention = async () => {
    const parsed = Number(retentionInput.trim())
    if (
      !Number.isInteger(parsed) ||
      parsed < RETENTION_MIN_DAYS ||
      parsed > RETENTION_MAX_DAYS
    ) {
      setRetentionError(
        `Informe um prazo inteiro entre ${RETENTION_MIN_DAYS} e ${RETENTION_MAX_DAYS} dias.`,
      )
      return
    }
    setRetentionError("")
    setSavingRetention(true)
    try {
      await privacy.saveRetention(parsed)
    } catch (error) {
      setRetentionError(describeApiError(error))
    } finally {
      setSavingRetention(false)
    }
  }

  const handleSubmitLgpd = async () => {
    const trimmedUserId = subjectUserId.trim()
    if (!trimmedUserId) {
      setLgpdError("Selecione ou informe o titular dos dados.")
      return
    }
    if (requestType === "DELETE" && !confirmErasure) {
      setLgpdError(
        "Marque a confirmação de ciência antes de anonimizar os dados do titular.",
      )
      return
    }
    setLgpdError("")
    setSubmittingLgpd(true)
    try {
      const response = await privacy.submitDataSubjectRequest(
        requestType,
        trimmedUserId,
      )
      setLastResult(response)
      setConfirmErasure(false)
    } catch (error) {
      setLgpdError(describeApiError(error))
    } finally {
      setSubmittingLgpd(false)
    }
  }

  return (
    <section
      className="panel institution-card"
      aria-label="Retenção e privacidade (LGPD)"
    >
      <div className="institution-card__heading">
        <span>
          <Icon name="shield" size={24} />
        </span>
        <div>
          <h2>Retenção e privacidade (LGPD)</h2>
          <p>
            Configure o prazo de guarda de mídias/transcrições e atenda
            solicitações de titulares de dados.
          </p>
        </div>
      </div>

      <div className="extracted-fields-list">
        <article className="extracted-field-card">
          <div className="extracted-field-card__header">
            <div>
              <strong>Retenção automática de mídias e transcrições</strong>
              <small className="muted" style={{ display: "block" }}>
                Prazo atual: {privacy.retentionDays} dias. Ao expirar, mídias
                originais e transcrições são removidas automaticamente, enquanto
                os documentos institucionais gerados permanecem preservados.
              </small>
            </div>
          </div>

          {retentionError && (
            <div className="form-alert" role="alert">
              {retentionError}
            </div>
          )}

          {isAdmin && (
            <div className="document-diff-controls">
              <Field
                label="Prazo de retenção (dias)"
                type="number"
                value={retentionInput}
                onChange={(event) => {
                  setRetentionInput(event.target.value)
                  setRetentionError("")
                }}
              />
              <Button
                variant="secondary"
                disabled={savingRetention}
                onClick={handleSaveRetention}
              >
                {savingRetention ? "Salvando..." : "Salvar retenção"}
              </Button>
            </div>
          )}
        </article>

        {isAdmin && (
          <article className="extracted-field-card">
            <div>
              <strong>Solicitações de titulares (Art. 18 da LGPD)</strong>
              <small className="muted" style={{ display: "block" }}>
                Exporte os dados vinculados a um usuário (acesso/portabilidade)
                ou execute a anonimização definitiva mantendo registros legais e
                auditoria.
              </small>
            </div>

            {lgpdError && (
              <div className="form-alert" role="alert">
                {lgpdError}
              </div>
            )}

            <div className="form-grid">
              {privacy.teamUsers.length > 0 ? (
                <SelectField
                  label="Titular dos dados"
                  value={subjectUserId}
                  onChange={(event) => {
                    setSubjectUserId(event.target.value)
                    setLgpdError("")
                  }}
                >
                  {privacy.teamUsers.map((member) => (
                    <option key={member.id} value={member.id}>
                      {member.name} ({member.email})
                    </option>
                  ))}
                </SelectField>
              ) : (
                <Field
                  label="ID do titular dos dados"
                  placeholder="UUID do usuário na instituição"
                  value={subjectUserId}
                  onChange={(event) => {
                    setSubjectUserId(event.target.value)
                    setLgpdError("")
                  }}
                />
              )}

              <SelectField
                label="Tipo de solicitação"
                value={requestType}
                onChange={(event) => {
                  setRequestType(event.target.value as DataSubjectRequestType)
                  setConfirmErasure(false)
                  setLgpdError("")
                }}
              >
                <option value="EXPORT">
                  Exportação de dados (Acesso / Portabilidade)
                </option>
                <option value="DELETE">
                  Exclusão / Anonimização do titular
                </option>
              </SelectField>
            </div>

            {requestType === "DELETE" && (
              <label className="template-field-checkbox">
                <input
                  type="checkbox"
                  checked={confirmErasure}
                  onChange={(event) => {
                    setConfirmErasure(event.target.checked)
                    setLgpdError("")
                  }}
                />
                <span>
                  Confirmo ciência de que a anonimização é irreversível e remove
                  os dados pessoais do titular, preservando documentos e trilha
                  de auditoria sem identificação pessoal.
                </span>
              </label>
            )}

            <div className="form-actions">
              <Button
                variant={requestType === "DELETE" ? "secondary" : "primary"}
                disabled={submittingLgpd}
                onClick={handleSubmitLgpd}
              >
                {submittingLgpd
                  ? "Processando solicitação..."
                  : requestType === "EXPORT"
                    ? "Gerar exportação LGPD"
                    : "Executar anonimização LGPD"}
              </Button>
            </div>

            {lastResult && lastResult.export && (
              <div className="document-suggestion-box" role="status">
                <strong>
                  Pacote de exportação gerado em{" "}
                  {formatDate(lastResult.processed_at)}
                </strong>
                <small className="muted">
                  Mídias: {lastResult.export.media.length} · Documentos:{" "}
                  {lastResult.export.documents.length} · Versões:{" "}
                  {lastResult.export.document_versions.length} · Modelos:{" "}
                  {lastResult.export.templates.length} · Eventos de auditoria:{" "}
                  {lastResult.export.audit_events.length}
                </small>
                <div className="form-actions">
                  <Button
                    variant="secondary"
                    onClick={() =>
                      downloadJsonReport(lastResult, lastResult.subject_user_id)
                    }
                  >
                    Baixar pacote JSON
                  </Button>
                </div>
              </div>
            )}

            {lastResult && lastResult.erasure && (
              <div className="document-suggestion-box" role="status">
                <strong>
                  Comprovante de anonimização (
                  {formatDate(lastResult.erasure.anonymized_at)})
                </strong>
                <small className="muted">
                  Compartilhamentos de mídia removidos:{" "}
                  {lastResult.erasure.media_shares_removed} ·{" "}
                  {lastResult.erasure.already_anonymized
                    ? "Titular já estava anonimizado anteriormente."
                    : "Dados pessoais do titular anonimizados com sucesso."}
                </small>
                {lastResult.erasure.retained.length > 0 && (
                  <small className="muted">
                    Registros preservados sem identificação:{" "}
                    {lastResult.erasure.retained.join(", ")}
                  </small>
                )}
              </div>
            )}
          </article>
        )}
      </div>
    </section>
  )
}
