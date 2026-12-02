import { FormEvent, useEffect, useRef, useState } from "react"
import { Button, Field, FileUpload, Modal } from "@/components/ui"
import { formatFileSize } from "@/lib/formatters"
import { inferMediaKind } from "@/lib/mock-api"
import type { MediaItem, User } from "@/lib/types"
import {
  DEFAULT_MAX_CONCURRENCY,
  DEFAULT_PART_SIZE_BYTES,
  MAX_MEDIA_SIZE_BYTES,
  MultipartUploadController,
  type MultipartUploadSnapshot,
  type MultipartUploadTransport,
  calculateTotalParts,
  formatRemainingTime,
  formatTransferSpeed,
  validateMediaFile,
} from "./multipart-upload"

export interface MultipartUploadModalProps {
  currentUser: User
  transport?: MultipartUploadTransport
  partSizeBytes?: number
  maxConcurrency?: number
  retryDelaysMs?: number[]
  onCompleted: (mediaItem: MediaItem) => void
  onClose: () => void
  onNotify?: (message: string) => void
  /** Lê a duração real do arquivo antes do envio (usado com a API real). */
  readDuration?: (file: File) => Promise<number | null>
}

export function MultipartUploadModal({
  currentUser,
  transport,
  partSizeBytes = DEFAULT_PART_SIZE_BYTES,
  maxConcurrency = DEFAULT_MAX_CONCURRENCY,
  retryDelaysMs,
  onCompleted,
  onClose,
  onNotify,
  readDuration,
}: MultipartUploadModalProps) {
  const [title, setTitle] = useState("")
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [formError, setFormError] = useState("")
  const [snapshot, setSnapshot] = useState<MultipartUploadSnapshot | null>(null)

  const controllerRef = useRef<MultipartUploadController | null>(null)
  const durationRef = useRef<number | null>(null)

  useEffect(() => {
    return () => {
      const active = controllerRef.current
      if (active && active.getSnapshot().status === "uploading") {
        void active.cancel()
      }
    }
  }, [])

  const isUploading = snapshot?.status === "uploading"
  const isPaused = snapshot?.status === "paused"

  const finalizeMediaItem = (file: File, mediaId: string) => {
    const resolvedTitle = title.trim() || file.name.replace(/\.[^/.]+$/, "")
    const kind = inferMediaKind(file.name, file.type)
    onCompleted({
      id: mediaId,
      institutionId: currentUser.institutionId,
      title: resolvedTitle,
      fileName: file.name,
      kind,
      mimeType: file.type || (kind === "Áudio" ? "audio/mpeg" : "video/mp4"),
      durationSeconds: durationRef.current ?? 1800,
      sizeBytes: file.size || 50 * 1024 * 1024,
      status: "Na fila",
      progressPercent: 15,
      uploadedBy: currentUser.id,
      createdAt: new Date().toISOString(),
    })
    onClose()
  }

  const handleFileSelect = (file: File) => {
    const validation = validateMediaFile(file)
    if (!validation.valid) {
      setSelectedFile(null)
      setFormError(validation.error || "Arquivo inválido.")
      return
    }
    setSelectedFile(file)
    setFormError("")
    setSnapshot(null)
    controllerRef.current = null
  }

  const handleStartUpload = async (event: FormEvent) => {
    event.preventDefault()
    if (!selectedFile) {
      setFormError("Selecione um arquivo de áudio ou vídeo.")
      return
    }

    const validation = validateMediaFile(selectedFile)
    if (!validation.valid) {
      setFormError(validation.error || "Arquivo inválido.")
      return
    }

    setFormError("")
    durationRef.current = readDuration ? await readDuration(selectedFile) : null
    const controller = new MultipartUploadController({
      file: selectedFile,
      durationSeconds: durationRef.current ?? undefined,
      transport,
      partSizeBytes,
      maxConcurrency,
      retryDelaysMs,
      onProgress: (nextSnapshot) => setSnapshot(nextSnapshot),
    })
    controllerRef.current = controller

    try {
      const result = await controller.start()
      finalizeMediaItem(selectedFile, result.mediaId)
    } catch (error) {
      const latest = controller.getSnapshot()
      if (latest.status === "canceled") {
        onNotify?.("Upload cancelado e partes temporárias descartadas.")
        return
      }
      setFormError(
        error instanceof Error
          ? error.message
          : "Conexão interrompida. Clique em Retomar envio para continuar.",
      )
    }
  }

  const handleResumeUpload = async () => {
    const controller = controllerRef.current
    if (!controller || !selectedFile) return
    setFormError("")
    try {
      const result = await controller.resume()
      finalizeMediaItem(selectedFile, result.mediaId)
    } catch (error) {
      const latest = controller.getSnapshot()
      if (latest.status === "canceled") {
        onNotify?.("Upload cancelado e partes temporárias descartadas.")
        return
      }
      setFormError(
        error instanceof Error
          ? error.message
          : "Conexão interrompida novamente. Tente retomar quando a rede estabilizar.",
      )
    }
  }

  const handleCancelUpload = async () => {
    const controller = controllerRef.current
    if (controller) {
      await controller.cancel()
      controllerRef.current = null
      onNotify?.("Upload cancelado e partes temporárias descartadas.")
    }
    onClose()
  }

  const estimatedParts = selectedFile
    ? calculateTotalParts(selectedFile.size, partSizeBytes)
    : 0

  return (
    <Modal
      eyebrow="UPLOAD DE MÍDIA"
      title="Enviar gravação de reunião"
      description="Envio direto em partes de 50 MB com retomada após queda de rede. Limite: 10 GB e duração máxima de 2h30."
      onClose={() => {
        if (isUploading || isPaused) {
          void handleCancelUpload()
        } else {
          onClose()
        }
      }}
    >
      <form className="form-stack" onSubmit={handleStartUpload}>
        {formError && (
          <div className="form-alert" role="alert">
            {formError}
          </div>
        )}

        <Field
          label="Título da reunião"
          optional
          placeholder="Ex.: Reunião do Conselho Escolar — Junho"
          value={title}
          disabled={isUploading || isPaused}
          onChange={(event) => setTitle(event.target.value)}
        />

        {!isUploading && !isPaused && (
          <FileUpload
            accept=".mp4,.mkv,.mov,.webm,.mp3,.wav,.m4a,.flac,.ogg,video/*,audio/*"
            description="Formatos aceitos: MP4, MKV, MOV, WEBM, MP3, WAV, M4A, FLAC ou OGG · Limite máximo: 10 GB / 2h30"
            maxSizeBytes={MAX_MEDIA_SIZE_BYTES}
            onFileSelect={handleFileSelect}
          />
        )}

        {selectedFile && !snapshot && (
          <div className="multipart-summary" role="status">
            <span>
              <strong>{selectedFile.name}</strong> ·{" "}
              {formatFileSize(selectedFile.size)}
            </span>
            <small>
              Será enviado em {estimatedParts}{" "}
              {estimatedParts === 1 ? "parte" : "partes"} de até{" "}
              {formatFileSize(partSizeBytes)} (máx. {maxConcurrency} em
              paralelo)
            </small>
          </div>
        )}

        {snapshot && (isUploading || isPaused) && (
          <div
            className="multipart-progress-card"
            role="status"
            aria-live="polite"
          >
            <div className="multipart-progress-card__header">
              <strong>
                {isPaused
                  ? "Upload pausado por queda de conexão"
                  : `Enviando "${selectedFile?.name}"`}
              </strong>
              <span>{snapshot.progressPercent}%</span>
            </div>

            <div
              className="upload-progress"
              role="progressbar"
              aria-label="Progresso do upload multipart"
              aria-valuenow={snapshot.progressPercent}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className="upload-progress__bar"
                style={{ width: `${snapshot.progressPercent}%` }}
              />
            </div>

            <dl className="multipart-metrics">
              <div>
                <dt>Enviado</dt>
                <dd>
                  {formatFileSize(snapshot.uploadedBytes)} /{" "}
                  {formatFileSize(snapshot.totalBytes)}
                </dd>
              </div>
              <div>
                <dt>Partes</dt>
                <dd>
                  {snapshot.completedPartsCount} de {snapshot.totalParts}
                </dd>
              </div>
              <div>
                <dt>Velocidade</dt>
                <dd data-testid="upload-speed">
                  {formatTransferSpeed(snapshot.speedBytesPerSecond)}
                </dd>
              </div>
              <div>
                <dt>Tempo restante</dt>
                <dd data-testid="upload-eta">
                  {isPaused
                    ? "Pausado"
                    : formatRemainingTime(snapshot.etaSeconds)}
                </dd>
              </div>
            </dl>
          </div>
        )}

        <div className="form-actions">
          {isUploading || isPaused ? (
            <>
              <Button
                variant="danger"
                icon="close"
                onClick={() => void handleCancelUpload()}
              >
                Cancelar upload
              </Button>
              {isPaused && (
                <Button
                  icon="refresh"
                  onClick={() => void handleResumeUpload()}
                >
                  Retomar envio
                </Button>
              )}
            </>
          ) : (
            <>
              <Button variant="secondary" onClick={onClose}>
                Cancelar
              </Button>
              <Button type="submit" icon="upload" disabled={!selectedFile}>
                Iniciar envio
              </Button>
            </>
          )}
        </div>
      </form>
    </Modal>
  )
}
