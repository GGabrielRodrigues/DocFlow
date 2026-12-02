import { FormEvent, useState } from "react"
import { Icon } from "@/components/Icon"
import { Button, Modal, SelectField } from "@/components/ui"
import { formatDuration, formatFileSize } from "@/lib/formatters"
import type { MediaItem } from "@/lib/types"
import {
  TRANSCRIPT_LANGUAGES,
  type TranscriptionRequestOptions,
} from "./transcripts-api"

export interface RequestTranscriptionModalProps {
  media: MediaItem[]
  initialMediaId?: string
  /**
   * Com a API real o provedor e o consentimento são configurados na instituição;
   * o formulário pede idioma e número esperado de falantes (FE-19).
   */
  apiMode?: boolean
  onSubmit: (
    mediaId: string,
    provider: string,
    options: TranscriptionRequestOptions,
  ) => void
  onClose: () => void
}

export function RequestTranscriptionModal({
  media,
  initialMediaId,
  apiMode = false,
  onSubmit,
  onClose,
}: RequestTranscriptionModalProps) {
  const eligibleMedia = media.filter(
    (item) => item.status === "Pronto" || item.status === "Transcrito",
  )

  const [selectedMediaId, setSelectedMediaId] = useState(
    initialMediaId && eligibleMedia.some((m) => m.id === initialMediaId)
      ? initialMediaId
      : (eligibleMedia[0]?.id ?? ""),
  )
  const [provider, setProvider] = useState("Deepgram Nova-3")
  const [consentAccepted, setConsentAccepted] = useState(true)
  const [language, setLanguage] = useState("pt-BR")
  const [expectedSpeakers, setExpectedSpeakers] = useState("")
  const [error, setError] = useState("")

  const selectedMedia = eligibleMedia.find(
    (item) => item.id === selectedMediaId,
  )

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (!selectedMediaId) {
      setError("Selecione uma gravação pronta para solicitar a transcrição.")
      return
    }
    if (!apiMode && !consentAccepted) {
      setError(
        "Confirme o consentimento institucional para envio ao provedor de IA em nuvem.",
      )
      return
    }
    const speakers = expectedSpeakers.trim()
      ? Number(expectedSpeakers)
      : undefined
    if (
      speakers !== undefined &&
      (!Number.isInteger(speakers) || speakers < 1)
    ) {
      setError("Informe um número inteiro de falantes (1 ou mais).")
      return
    }
    onSubmit(selectedMediaId, provider, {
      language: apiMode ? language : "pt-BR",
      expectedSpeakers: speakers,
    })
    onClose()
  }

  return (
    <Modal
      eyebrow="SOLICITAR TRANSCRIÇÃO"
      title="Nova transcrição com diarização"
      description="Transcreva gravações em português (pt-BR) com marcação de tempo e separação automática de falantes."
      onClose={onClose}
    >
      <form className="form-stack" onSubmit={handleSubmit}>
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}

        {eligibleMedia.length === 0 ? (
          <div className="form-alert" role="status">
            Nenhuma gravação pronta disponível para transcrição. Envie e aguarde
            o processamento de uma mídia primeiro.
          </div>
        ) : (
          <SelectField
            label="Gravação de mídia"
            value={selectedMediaId}
            onChange={(event) => {
              setSelectedMediaId(event.target.value)
              setError("")
            }}
          >
            {eligibleMedia.map((item) => (
              <option key={item.id} value={item.id}>
                {item.title} ({formatDuration(item.durationSeconds)} ·{" "}
                {formatFileSize(item.sizeBytes)})
              </option>
            ))}
          </SelectField>
        )}

        {apiMode ? (
          <>
            <SelectField
              label="Idioma da gravação"
              value={language}
              onChange={(event) => setLanguage(event.target.value)}
            >
              {TRANSCRIPT_LANGUAGES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label} ({item.value})
                </option>
              ))}
            </SelectField>
            <label className="field">
              <span className="field__label">
                Número esperado de falantes (opcional)
              </span>
              <input
                className="input"
                type="number"
                min={1}
                step={1}
                inputMode="numeric"
                aria-label="Número esperado de falantes"
                value={expectedSpeakers}
                onChange={(event) => {
                  setExpectedSpeakers(event.target.value)
                  setError("")
                }}
                placeholder="Detectar automaticamente"
              />
            </label>
          </>
        ) : (
          <SelectField
            label="Provedor de IA em nuvem"
            value={provider}
            onChange={(event) => setProvider(event.target.value)}
          >
            <option value="Deepgram Nova-3">
              Deepgram Nova-3 (Recomendado · pt-BR)
            </option>
            <option value="AssemblyAI Universal-2">
              AssemblyAI Universal-2 (pt-BR)
            </option>
          </SelectField>
        )}

        <div className="role-note">
          <Icon name="mic" size={18} />
          <span>
            <strong>
              {apiMode
                ? `Idioma: ${language} · Diarização ativa`
                : "Idioma: Português (pt-BR) · Diarização ativa"}
            </strong>
            <small>
              Idioma configurado para português do Brasil. Os falantes serão
              identificados como &ldquo;Falante 1&rdquo;, &ldquo;Falante
              2&rdquo; até revisão humana.
            </small>
          </span>
        </div>

        {!apiMode && (
          <label
            style={{
              display: "flex",
              alignItems: "flex-start",
              gap: "10px",
              fontSize: "13px",
              cursor: "pointer",
            }}
          >
            <input
              type="checkbox"
              checked={consentAccepted}
              onChange={(event) => {
                setConsentAccepted(event.target.checked)
                setError("")
              }}
              style={{ marginTop: "3px" }}
            />
            <span>
              Confirmo que esta instituição habilitou o provedor{" "}
              <strong>{provider}</strong> para processamento em nuvem.
            </span>
          </label>
        )}

        {selectedMedia && (
          <small className="muted">
            Arquivo: <strong>{selectedMedia.fileName}</strong>
          </small>
        )}

        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button
            type="submit"
            icon="mic"
            disabled={eligibleMedia.length === 0}
          >
            Iniciar transcrição
          </Button>
        </div>
      </form>
    </Modal>
  )
}
