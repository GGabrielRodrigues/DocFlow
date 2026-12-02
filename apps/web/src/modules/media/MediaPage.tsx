import { useEffect, useState } from "react"

import { Icon } from "@/components/Icon"

import {
  Badge,
  Button,
  DataTable,
  EmptyState,
  Modal,
  PageHeader,
} from "@/components/ui"

import { formatDate, formatDuration, formatFileSize } from "@/lib/formatters"

import { docflowApi, inferMediaKind } from "@/lib/mock-api"

import type {
  CompressionJob,
  CompressionProfile,
  MediaItem,
  MediaKind,
  MediaStatus,
  Page,
  User,
} from "@/lib/types"

import { CompressionModal } from "./CompressionModal"

import { MultipartUploadModal } from "./MultipartUploadModal"

import {
  calculateCompressionSavings,
  useCompressionRealtime,
} from "./compression-realtime"

import { useMediaRealtime } from "./media-realtime"

import { triggerBrowserDownload, type MediaUrlPurpose } from "./media-api"

import type { MultipartUploadTransport } from "./multipart-upload"

const STATUS_FILTERS: ("Todos" | MediaStatus)[] = [
  "Todos",

  "Na fila",

  "Em processamento",

  "Pronto",

  "Transcrito",

  "Falhou",

  "Cancelado",
]

export interface MediaPageProps {
  media: MediaItem[]

  compressionJobs?: CompressionJob[]

  users: User[]

  currentUser: User

  pollIntervalMs?: number

  uploadTransport?: MultipartUploadTransport

  readMediaDuration?: (file: File) => Promise<number | null>

  onNavigate: (page: Page) => void

  onUpload?: (mediaItem: MediaItem) => void

  onDelete?: (mediaId: string) => void

  onCancelJob?: (mediaId: string) => void

  onRetryJob?: (mediaId: string) => void

  onRequestTranscription?: (mediaId: string) => void

  /** Abre a transcrição mais recente da mídia no editor (API, FE-19). */
  onOpenTranscript?: (mediaId: string, transcriptId: string) => void

  onRequestCompression?: (mediaId: string, profile: CompressionProfile) => void

  onCancelCompressionJob?: (jobId: string) => void

  onRetryCompressionJob?: (jobId: string) => void

  /** Acompanhamento dos jobs de compressão pela API (FE-23); sem ela, `mock-api`. */
  advanceCompressionJobs?: () => Promise<string[]>

  onDownload?: (mediaItem: MediaItem, signedUrl: string) => void

  onRefresh?: () => void

  onNotify?: (message: string) => void

  /**
   * Resolve a URL assinada (pré-visualização ou download). Sem ela, usa o `mock-api`.
   * Com a API real, o download é disparado no navegador a partir da URL retornada.
   */
  resolveMediaUrl?: (
    item: MediaItem,
    purpose: MediaUrlPurpose,
  ) => Promise<string>
}

export function MediaPage({
  media,

  compressionJobs = [],

  users,

  currentUser,

  pollIntervalMs = 2500,

  uploadTransport,

  readMediaDuration,

  onNavigate,

  onUpload,

  onDelete,

  onCancelJob,

  onRetryJob,

  onRequestTranscription,
  onOpenTranscript,

  onRequestCompression,

  onCancelCompressionJob,

  onRetryCompressionJob,

  advanceCompressionJobs,

  onDownload,

  onRefresh,

  onNotify,

  resolveMediaUrl,
}: MediaPageProps) {
  const [query, setQuery] = useState("")

  const [statusFilter, setStatusFilter] = useState<"Todos" | MediaStatus>(
    "Todos",
  )

  const [kindFilter, setKindFilter] = useState<"Todos os formatos" | MediaKind>(
    "Todos os formatos",
  )

  const [uploadModalOpen, setUploadModalOpen] = useState(false)

  const [compressionModalMediaId, setCompressionModalMediaId] =
    useState<string | null>(null)

  const [compressionModalOpen, setCompressionModalOpen] = useState(false)

  const [previewMedia, setPreviewMedia] = useState<MediaItem | null>(null)

  const [deleteTarget, setDeleteTarget] = useState<MediaItem | null>(null)

  const [previewUrl, setPreviewUrl] = useState<string | null>(null)

  const [previewError, setPreviewError] = useState("")

  const getMediaUrl = async (
    item: MediaItem,
    purpose: MediaUrlPurpose,
  ): Promise<string> =>
    resolveMediaUrl
      ? resolveMediaUrl(item, purpose)
      : docflowApi.getSignedMediaUrl(currentUser, item.id, purpose)

  useEffect(() => {
    setPreviewUrl(null)
    setPreviewError("")
    if (!previewMedia) return
    let active = true
    getMediaUrl(previewMedia, "preview")
      .then((url) => {
        if (active) setPreviewUrl(url)
      })
      .catch((error: unknown) => {
        if (active) {
          setPreviewError(
            error instanceof Error
              ? error.message
              : "Não foi possível carregar a pré-visualização.",
          )
        }
      })
    return () => {
      active = false
    }
    // getMediaUrl depende só de props estáveis durante a pré-visualização.
  }, [previewMedia])

  const isAdmin = currentUser.role === "Administrador da instituição"

  const { hasActiveJobs } = useMediaRealtime({
    media,

    institutionId: currentUser.institutionId,

    pollIntervalMs,

    onRefresh: () => onRefresh?.(),

    onCompleted: (completedTitles) => {
      if (completedTitles.length === 1) {
        onNotify?.(`Processamento concluído: "${completedTitles[0]}".`)
      } else if (completedTitles.length > 1) {
        onNotify?.(
          `${completedTitles.length} gravações concluíram o processamento.`,
        )
      }
    },
  })

  useCompressionRealtime({
    jobs: compressionJobs,
    institutionId: currentUser.institutionId,
    pollIntervalMs,
    advance: advanceCompressionJobs,
    onRefresh: () => onRefresh?.(),
    onCompleted: (completedTitles) => {
      if (completedTitles.length === 1) {
        onNotify?.(
          `Compressão concluída: "${completedTitles[0]}" salva como novo arquivo.`,
        )
      } else if (completedTitles.length > 1) {
        onNotify?.(
          `${completedTitles.length} compressões concluídas e salvas como novos arquivos.`,
        )
      }
    },
  })

  const visible = media.filter((item) => {
    const resolvedKind =
      item.kind || inferMediaKind(item.fileName, item.mimeType)

    const matchesStatus =
      statusFilter === "Todos" || item.status === statusFilter

    const matchesKind =
      kindFilter === "Todos os formatos" || resolvedKind === kindFilter

    const normalizedQuery = query.trim().toLowerCase()

    const matchesQuery =
      !normalizedQuery ||
      item.title.toLowerCase().includes(normalizedQuery) ||
      item.fileName.toLowerCase().includes(normalizedQuery)

    return matchesStatus && matchesKind && matchesQuery
  })

  const canManageMedia = (item: MediaItem): boolean => {
    return isAdmin || item.uploadedBy === currentUser.id
  }

  const handleDownload = async (item: MediaItem) => {
    try {
      const signedUrl = await getMediaUrl(item, "download")
      if (resolveMediaUrl) {
        triggerBrowserDownload(signedUrl, item.fileName)
      }
      onDownload?.(item, signedUrl)
      onNotify?.(`Download iniciado: "${item.fileName}".`)
    } catch (error) {
      onNotify?.(
        error instanceof Error
          ? error.message
          : "Não foi possível gerar o link de download.",
      )
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="BIBLIOTECA DE MÍDIAS"
        title="Gravações da instituição"
        description="Gerencie vídeos e áudios de reuniões, acompanhe o processamento em tempo real e pré-visualize gravações."
        action={
          <div className="form-actions">
            {onRequestCompression && (
              <Button
                variant="secondary"
                icon="layers"
                onClick={() => {
                  setCompressionModalMediaId(null)
                  setCompressionModalOpen(true)
                }}
              >
                Comprimir vídeo
              </Button>
            )}
            <Button
              variant="secondary"
              icon="mic"
              onClick={() => onNavigate("transcripts")}
            >
              Ver transcrições
            </Button>
            <Button icon="upload" onClick={() => setUploadModalOpen(true)}>
              Enviar gravação
            </Button>
          </div>
        }
      />

      <section className="panel">
        {hasActiveJobs && (
          <div
            className="realtime-banner"
            role="status"
            aria-live="polite"
            aria-atomic="true"
          >
            <span className="realtime-banner__pulse">
              <span className="realtime-banner__dot" aria-hidden="true" />
              Sincronizando status de processamento em tempo real
              (SSE/Polling)...
            </span>
            <small>Atualização automática ativa</small>
          </div>
        )}

        <div className="toolbar">
          <div className="toolbar__controls">
            <label className="search">
              <Icon name="search" size={17} />
              <input
                aria-label="Buscar mídias por título ou arquivo"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Buscar por título ou arquivo..."
              />
            </label>
            <span className="select-wrap">
              <select
                aria-label="Filtrar por formato de mídia"
                className="input toolbar__select"
                value={kindFilter}
                onChange={(event) =>
                  setKindFilter(
                    event.target.value as "Todos os formatos" | MediaKind,
                  )
                }
              >
                <option value="Todos os formatos">Todos os formatos</option>
                <option value="Vídeo">Vídeo</option>
                <option value="Áudio">Áudio</option>
              </select>
              <Icon name="chevron" size={14} />
            </span>
          </div>

          <div
            className="filter-tabs"
            role="group"
            aria-label="Filtrar mídias por status"
          >
            {STATUS_FILTERS.map((item) => (
              <button
                type="button"
                className={statusFilter === item ? "active" : ""}
                aria-pressed={statusFilter === item}
                onClick={() => setStatusFilter(item)}
                key={item}
              >
                {item}
              </button>
            ))}
          </div>
        </div>

        <DataTable
          caption="Gravações de áudio e vídeo da instituição"
          headers={[
            "Gravação",

            "Formato",

            "Duração",

            "Tamanho",

            "Enviado por",

            "Data",

            "Status",

            "Ações",
          ]}
          hasRows={visible.length > 0}
          emptyState={
            <EmptyState
              icon="video"
              title="Nenhuma mídia encontrada"
              description="Ajuste os filtros de busca ou envie uma nova gravação de reunião (até 10 GB / 2h30)."
              action={
                <Button icon="upload" onClick={() => setUploadModalOpen(true)}>
                  Enviar gravação
                </Button>
              }
            />
          }
        >
          {visible.map((item) => {
            const resolvedKind =
              item.kind || inferMediaKind(item.fileName, item.mimeType)

            const isProcessing =
              item.status === "Na fila" || item.status === "Em processamento"

            const isFailedOrCanceled =
              item.status === "Falhou" || item.status === "Cancelado"

            const progressValue =
              item.progressPercent ?? (isProcessing ? 25 : 100)

            return (
              <tr key={item.id}>
                <td>
                  <strong>{item.title}</strong>
                  <br />
                  <small className="muted">{item.fileName}</small>
                </td>
                <td>{resolvedKind}</td>
                <td>{formatDuration(item.durationSeconds)}</td>
                <td>{formatFileSize(item.sizeBytes)}</td>
                <td>
                  {users.find((u) => u.id === item.uploadedBy)?.name ||
                    "Usuário"}
                </td>
                <td>{formatDate(item.createdAt)}</td>
                <td>
                  <div className="media-status-cell">
                    <Badge status={item.status} />
                    {isProcessing && (
                      <>
                        <div
                          className="upload-progress"
                          role="progressbar"
                          aria-label={`Progresso de ${item.title}`}
                          aria-valuenow={progressValue}
                          aria-valuemin={0}
                          aria-valuemax={100}
                        >
                          <div
                            className="upload-progress__bar"
                            style={{ width: `${progressValue}%` }}
                          />
                        </div>
                        <small>{progressValue}% concluído</small>
                      </>
                    )}
                    {item.errorMessage && (
                      <small className="field__error">
                        {item.errorMessage}
                      </small>
                    )}
                  </div>
                </td>
                <td>
                  <div className="media-actions">
                    <button
                      type="button"
                      className="icon-button"
                      onClick={() => setPreviewMedia(item)}
                      aria-label={`Pré-visualizar ${item.title}`}
                      title="Pré-visualizar"
                    >
                      <Icon name="play" size={16} />
                    </button>
                    <button
                      type="button"
                      className="icon-button"
                      onClick={() => handleDownload(item)}
                      aria-label={`Baixar ${item.title}`}
                      title="Baixar arquivo"
                    >
                      <Icon name="download" size={16} />
                    </button>
                    {item.status === "Pronto" && onRequestTranscription && (
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() => onRequestTranscription(item.id)}
                        aria-label={`Solicitar transcrição de ${item.title}`}
                        title="Solicitar transcrição (pt-BR)"
                      >
                        <Icon name="mic" size={16} />
                      </button>
                    )}
                    {item.latestTranscriptId && onOpenTranscript && (
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() =>
                          onOpenTranscript(
                            item.id,
                            item.latestTranscriptId as string,
                          )
                        }
                        aria-label={`Abrir transcrição de ${item.title}`}
                        title="Abrir transcrição no editor"
                      >
                        <Icon name="file" size={16} />
                      </button>
                    )}
                    {resolvedKind === "Vídeo" &&
                      (item.status === "Pronto" ||
                        item.status === "Transcrito") &&
                      onRequestCompression && (
                        <button
                          type="button"
                          className="icon-button"
                          onClick={() => {
                            setCompressionModalMediaId(item.id)
                            setCompressionModalOpen(true)
                          }}
                          aria-label={`Comprimir vídeo ${item.title}`}
                          title="Comprimir vídeo"
                        >
                          <Icon name="layers" size={16} />
                        </button>
                      )}
                    {isProcessing && canManageMedia(item) && (
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() => onCancelJob?.(item.id)}
                        aria-label={`Cancelar processamento de ${item.title}`}
                        title="Cancelar processamento"
                      >
                        <Icon name="close" size={16} />
                      </button>
                    )}
                    {isFailedOrCanceled && canManageMedia(item) && (
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() => onRetryJob?.(item.id)}
                        aria-label={`Reprocessar ${item.title}`}
                        title="Reprocessar"
                      >
                        <Icon name="refresh" size={16} />
                      </button>
                    )}
                    {canManageMedia(item) && (
                      <button
                        type="button"
                        className="icon-button icon-button--danger"
                        onClick={() => setDeleteTarget(item)}
                        aria-label={`Excluir ${item.title}`}
                        title="Excluir mídia"
                      >
                        <Icon name="trash" size={16} />
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            )
          })}
        </DataTable>
      </section>

      {compressionJobs.length > 0 && (
        <section className="panel" style={{ marginTop: "18px" }}>
          <div className="panel__header">
            <div>
              <h2>Compressões de vídeo</h2>
              <p>
                Compressão ilimitada com comparativo antes/depois e preservação
                do arquivo original.
              </p>
            </div>
            <Button
              variant="secondary"
              icon="layers"
              onClick={() => {
                setCompressionModalMediaId(null)
                setCompressionModalOpen(true)
              }}
            >
              Nova compressão
            </Button>
          </div>
          <DataTable
            caption="Jobs de compressão de vídeo da instituição"
            headers={[
              "Vídeo original",
              "Perfil",
              "Comparativo antes / depois",
              "Status",
              "Ações",
            ]}
            hasRows={compressionJobs.length > 0}
          >
            {compressionJobs.map((job) => {
              const isJobActive =
                job.status === "Na fila" || job.status === "Em processamento"
              const isJobRetryable =
                job.status === "Falhou" || job.status === "Cancelado"
              const savings =
                typeof job.compressedSizeBytes === "number"
                  ? calculateCompressionSavings(
                      job.originalSizeBytes,
                      job.compressedSizeBytes,
                    )
                  : null
              const outputMedia = job.outputMediaId
                ? media.find((m) => m.id === job.outputMediaId)
                : undefined

              return (
                <tr key={job.id}>
                  <td>
                    <strong>{job.sourceTitle}</strong>
                    <br />
                    <small className="muted">
                      {job.outputFileName || job.sourceFileName}
                    </small>
                  </td>
                  <td>{job.profileLabel}</td>
                  <td>
                    {typeof job.compressedSizeBytes === "number" && savings ? (
                      <div>
                        <strong>
                          {formatFileSize(job.originalSizeBytes)} →{" "}
                          {formatFileSize(job.compressedSizeBytes)}
                        </strong>
                        <br />
                        <small className="muted">
                          -{savings.reductionPercent}% · economia de{" "}
                          {formatFileSize(savings.savedBytes)}
                        </small>
                      </div>
                    ) : (
                      <small className="muted">
                        Original: {formatFileSize(job.originalSizeBytes)}
                      </small>
                    )}
                  </td>
                  <td>
                    <div className="media-status-cell">
                      <Badge status={job.status} />
                      {isJobActive && (
                        <>
                          <div
                            className="upload-progress"
                            role="progressbar"
                            aria-label={`Progresso da compressão de ${job.sourceTitle}`}
                            aria-valuenow={job.progressPercent}
                            aria-valuemin={0}
                            aria-valuemax={100}
                          >
                            <div
                              className="upload-progress__bar"
                              style={{ width: `${job.progressPercent}%` }}
                            />
                          </div>
                          <small>{job.progressPercent}% concluído</small>
                        </>
                      )}
                    </div>
                  </td>
                  <td>
                    <div className="media-actions">
                      {job.status === "Concluído" && outputMedia && (
                        <button
                          type="button"
                          className="icon-button"
                          onClick={() => handleDownload(outputMedia)}
                          aria-label={`Baixar versão comprimida de ${job.sourceTitle}`}
                          title="Baixar arquivo comprimido"
                        >
                          <Icon name="download" size={16} />
                        </button>
                      )}
                      {isJobActive && (
                        <button
                          type="button"
                          className="icon-button"
                          onClick={() => onCancelCompressionJob?.(job.id)}
                          aria-label={`Cancelar compressão de ${job.sourceTitle}`}
                          title="Cancelar compressão"
                        >
                          <Icon name="close" size={16} />
                        </button>
                      )}
                      {isJobRetryable && (
                        <button
                          type="button"
                          className="icon-button"
                          onClick={() => onRetryCompressionJob?.(job.id)}
                          aria-label={`Reprocessar compressão de ${job.sourceTitle}`}
                          title="Reprocessar compressão"
                        >
                          <Icon name="refresh" size={16} />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              )
            })}
          </DataTable>
        </section>
      )}

      {previewMedia && (
        <Modal
          eyebrow="PRÉ-VISUALIZAÇÃO DE MÍDIA"
          title={previewMedia.title}
          description={`Arquivo: ${previewMedia.fileName} · URL temporária assinada (Silo/S3)`}
          onClose={() => setPreviewMedia(null)}
        >
          <div className="media-preview">
            {previewError && (
              <div className="form-alert" role="alert">
                {previewError}
              </div>
            )}
            {(previewMedia.kind ||
              inferMediaKind(previewMedia.fileName, previewMedia.mimeType)) ===
            "Áudio" ? (
              <audio
                controls
                className="media-preview__audio"
                aria-label={`Player de áudio de ${previewMedia.title}`}
                src={previewUrl ?? undefined}
              >
                Seu navegador não suporta reprodução de áudio.
              </audio>
            ) : (
              <video
                controls
                className="media-preview__player"
                aria-label={`Player de vídeo de ${previewMedia.title}`}
                src={previewUrl ?? undefined}
              >
                Seu navegador não suporta reprodução de vídeo.
              </video>
            )}

            <dl className="details-grid">
              <div>
                <dt>Formato</dt>
                <dd>
                  {previewMedia.kind ||
                    inferMediaKind(
                      previewMedia.fileName,

                      previewMedia.mimeType,
                    )}
                </dd>
              </div>
              <div>
                <dt>Duração</dt>
                <dd>{formatDuration(previewMedia.durationSeconds)}</dd>
              </div>
              <div>
                <dt>Tamanho</dt>
                <dd>{formatFileSize(previewMedia.sizeBytes)}</dd>
              </div>
              <div>
                <dt>Status</dt>
                <dd>
                  <Badge status={previewMedia.status} />
                </dd>
              </div>
            </dl>

            <div className="form-actions">
              <Button variant="secondary" onClick={() => setPreviewMedia(null)}>
                Fechar
              </Button>
              <Button
                icon="download"
                onClick={() => handleDownload(previewMedia)}
              >
                Baixar original
              </Button>
            </div>
          </div>
        </Modal>
      )}

      {deleteTarget && (
        <Modal
          eyebrow="CONFIRMAR EXCLUSÃO"
          title={`Excluir "${deleteTarget.title}"?`}
          description="Esta ação removerá permanentemente o arquivo original do armazenamento e as transcrições derivadas. Documentos já aprovados permanecem preservados."
          onClose={() => setDeleteTarget(null)}
        >
          <div className="form-actions">
            <Button variant="secondary" onClick={() => setDeleteTarget(null)}>
              Cancelar
            </Button>
            <Button
              variant="danger"
              icon="trash"
              onClick={() => {
                onDelete?.(deleteTarget.id)

                setDeleteTarget(null)
              }}
            >
              Confirmar exclusão
            </Button>
          </div>
        </Modal>
      )}

      {uploadModalOpen && (
        <MultipartUploadModal
          currentUser={currentUser}
          transport={uploadTransport}
          readDuration={readMediaDuration}
          onCompleted={(mediaItem) => onUpload?.(mediaItem)}
          onClose={() => setUploadModalOpen(false)}
          onNotify={onNotify}
        />
      )}

      {compressionModalOpen && (
        <CompressionModal
          media={media}
          initialMediaId={compressionModalMediaId ?? undefined}
          onSubmit={(mediaId, profile) =>
            onRequestCompression?.(mediaId, profile)
          }
          onClose={() => {
            setCompressionModalOpen(false)
            setCompressionModalMediaId(null)
          }}
        />
      )}
    </>
  )
}
