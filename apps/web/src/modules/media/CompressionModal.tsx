import { FormEvent, useState } from "react"
import { Icon } from "@/components/Icon"
import { Button, Modal, SelectField } from "@/components/ui"
import { formatDuration, formatFileSize } from "@/lib/formatters"
import { inferMediaKind } from "@/lib/mock-api"
import type { CompressionProfile, MediaItem } from "@/lib/types"
import {
  COMPRESSION_PROFILES,
  calculateCompressionSavings,
} from "./compression-realtime"

export interface CompressionModalProps {
  media: MediaItem[]
  initialMediaId?: string
  onSubmit: (mediaId: string, profile: CompressionProfile) => void
  onClose: () => void
}

export function CompressionModal({
  media,
  initialMediaId,
  onSubmit,
  onClose,
}: CompressionModalProps) {
  const eligibleVideos = media.filter((item) => {
    const kind = item.kind || inferMediaKind(item.fileName, item.mimeType)
    return (
      kind === "Vídeo" &&
      (item.status === "Pronto" || item.status === "Transcrito")
    )
  })

  const [selectedMediaId, setSelectedMediaId] = useState(
    initialMediaId && eligibleVideos.some((m) => m.id === initialMediaId)
      ? initialMediaId
      : (eligibleVideos[0]?.id ?? ""),
  )
  const [profile, setProfile] = useState<CompressionProfile>("LIGHT")
  const [error, setError] = useState("")

  const selectedMedia = eligibleVideos.find(
    (item) => item.id === selectedMediaId,
  )
  const selectedProfile =
    COMPRESSION_PROFILES.find((item) => item.id === profile) ??
    COMPRESSION_PROFILES[0]!

  const estimatedBytes = selectedMedia
    ? Math.max(
        1024 * 1024,
        Math.round(selectedMedia.sizeBytes * selectedProfile.estimatedRatio),
      )
    : 0
  const estimatedSavings = selectedMedia
    ? calculateCompressionSavings(selectedMedia.sizeBytes, estimatedBytes)
    : { savedBytes: 0, reductionPercent: 0 }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (!selectedMediaId) {
      setError("Selecione um vídeo pronto para iniciar a compressão.")
      return
    }
    onSubmit(selectedMediaId, profile)
    onClose()
  }

  return (
    <Modal
      eyebrow="COMPRESSÃO DE VÍDEO (RF-08, RN-18)"
      title="Comprimir gravação de vídeo"
      description="Compressão ilimitada no MVP sem travar a interface. A versão comprimida é sempre salva como um novo arquivo, preservando o original (RN-18)."
      onClose={onClose}
    >
      <form className="form-stack" onSubmit={handleSubmit}>
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}

        {eligibleVideos.length === 0 ? (
          <div className="form-alert" role="status">
            Nenhum vídeo pronto disponível para compressão. Envie um vídeo e
            aguarde o processamento inicial.
          </div>
        ) : (
          <SelectField
            label="Vídeo de origem"
            value={selectedMediaId}
            onChange={(event) => {
              setSelectedMediaId(event.target.value)
              setError("")
            }}
          >
            {eligibleVideos.map((item) => (
              <option key={item.id} value={item.id}>
                {item.title} ({formatFileSize(item.sizeBytes)} ·{" "}
                {formatDuration(item.durationSeconds)})
              </option>
            ))}
          </SelectField>
        )}

        <fieldset className="compression-profiles">
          <legend className="field__label">Perfil de compressão</legend>
          <div className="compression-profiles__list">
            {COMPRESSION_PROFILES.map((item) => {
              const isSelected = profile === item.id
              return (
                <label
                  key={item.id}
                  className={`compression-profile-card ${
                    isSelected ? "compression-profile-card--active" : ""
                  }`.trim()}
                >
                  <input
                    type="radio"
                    name="compression-profile"
                    value={item.id}
                    checked={isSelected}
                    onChange={() => setProfile(item.id)}
                  />
                  <div>
                    <strong>{item.label}</strong>
                    <small>{item.description}</small>
                    <small className="muted">Saída: {item.outputFormat}</small>
                  </div>
                </label>
              )
            })}
          </div>
        </fieldset>

        {selectedMedia && (
          <div className="multipart-summary" role="status">
            <strong>Estimativa antes → depois</strong>
            <span>
              Original:{" "}
              <strong>{formatFileSize(selectedMedia.sizeBytes)}</strong> →
              Estimado: <strong>{formatFileSize(estimatedBytes)}</strong> ( ~
              {estimatedSavings.reductionPercent}% menor · economia de{" "}
              {formatFileSize(estimatedSavings.savedBytes)})
            </span>
          </div>
        )}

        <div className="role-note">
          <Icon name="shield" size={18} />
          <span>
            <strong>Compressão ilimitada e não destrutiva (RN-18)</strong>
            <small>
              Não consome cota de transcrição/IA e nunca sobrescreve o vídeo
              original. Um novo arquivo será criado na biblioteca ao concluir.
            </small>
          </span>
        </div>

        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button
            type="submit"
            icon="layers"
            disabled={eligibleVideos.length === 0}
          >
            Iniciar compressão
          </Button>
        </div>
      </form>
    </Modal>
  )
}
