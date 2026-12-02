import { useState } from "react"
import { Icon } from "@/components/Icon"
import {
  Badge,
  Button,
  DataTable,
  EmptyState,
  PageHeader,
} from "@/components/ui"
import { formatDate, formatDateTime } from "@/lib/formatters"
import type {
  MediaItem,
  Page,
  TranscriptItem,
  TranscriptionJob,
  TranscriptionJobStatus,
  User,
} from "@/lib/types"
import { RequestTranscriptionModal } from "./RequestTranscriptionModal"
import {
  TranscriptEditorPanel,
  type TranscriptEditorPanelProps,
} from "./TranscriptEditorPanel"
import type { TranscriptExportFormat } from "./transcript-utils"
import type { TranscriptionRequestOptions } from "./transcripts-api"
import { useTranscriptionRealtime } from "./transcription-realtime"

/** Recursos extras do editor oferecidos pela integração com a API (FE-19). */
export type TranscriptEditorExtras = Pick<TranscriptEditorPanelProps, "onExportFile" | "resolveMediaUrl" | "hasMoreSegments" | "loadingMoreSegments" | "onLoadMoreSegments" | "onMergeSpeakers" | "edits" | "resolveEditorName">

const JOB_STATUS_FILTERS: ("Todos" | TranscriptionJobStatus)[] = [
  "Todos",
  "Na fila",
  "Em processamento",
  "Concluído",
  "Falhou",
  "Cancelado",
]

export interface TranscriptsPageProps {
  transcripts: TranscriptItem[]
  jobs: TranscriptionJob[]
  media: MediaItem[]
  users: User[]
  currentUser: User
  pollIntervalMs?: number
  /** Formulário de solicitação no formato da API (idioma e nº de falantes). */
  apiMode?: boolean
  /** Abre o modal de solicitação já com a mídia selecionada. */
  initialRequestMediaId?: string
  /** Editor controlado pelo chamador (API): transcrição aberta e seus trechos. */
  openTranscriptId?: string | null
  onOpenTranscript?: (transcriptId: string | null) => void
  editorTranscript?: TranscriptItem
  editorLoading?: boolean
  editorExtras?: TranscriptEditorExtras
  onNavigate: (page: Page) => void
  onRequestTranscription?: (
    mediaId: string,
    provider: string,
    options: TranscriptionRequestOptions,
  ) => void
  onCancelTranscriptionJob?: (jobId: string) => void
  onRetryTranscriptionJob?: (jobId: string) => void
  onUpdateSegment?: (
    transcriptId: string,
    segmentId: string,
    text: string,
    speaker: string,
  ) => void
  onRenameSpeaker?: (
    transcriptId: string,
    oldSpeaker: string,
    newSpeaker: string,
  ) => void
  onExportTranscript?: (
    transcriptId: string,
    format: TranscriptExportFormat,
    fileName: string,
  ) => void
  onRefresh?: () => void
  onNotify?: (message: string) => void
}

export function TranscriptsPage({
  transcripts,
  jobs,
  media,
  users,
  currentUser,
  pollIntervalMs = 2500,
  apiMode = false,
  initialRequestMediaId,
  openTranscriptId,
  onOpenTranscript,
  editorTranscript,
  editorLoading = false,
  editorExtras,
  onNavigate,
  onRequestTranscription,
  onCancelTranscriptionJob,
  onRetryTranscriptionJob,
  onUpdateSegment,
  onRenameSpeaker,
  onExportTranscript,
  onRefresh,
  onNotify,
}: TranscriptsPageProps) {
  const [query, setQuery] = useState("")
  const [jobStatusFilter, setJobStatusFilter] =
    useState<"Todos" | TranscriptionJobStatus>("Todos")
  const [requestModalOpen, setRequestModalOpen] = useState(
    Boolean(initialRequestMediaId),
  )
  const [localEditorTranscriptId, setLocalEditorTranscriptId] =
    useState<string | null>(null)

  const isEditorControlled = onOpenTranscript !== undefined
  const activeEditorTranscriptId = isEditorControlled
    ? (openTranscriptId ?? null)
    : localEditorTranscriptId
  const setActiveEditorTranscriptId = (transcriptId: string | null) => {
    if (isEditorControlled) onOpenTranscript(transcriptId)
    else setLocalEditorTranscriptId(transcriptId)
  }

  const activeEditorTranscript = activeEditorTranscriptId
    ? editorTranscript?.id === activeEditorTranscriptId
      ? editorTranscript
      : isEditorControlled
        ? undefined
        : transcripts.find((tr) => tr.id === activeEditorTranscriptId)
    : undefined

  const { hasActiveJobs } = useTranscriptionRealtime({
    jobs,
    institutionId: currentUser.institutionId,
    pollIntervalMs,
    onRefresh: () => onRefresh?.(),
    onCompleted: (completedTitles) => {
      if (completedTitles.length === 1) {
        onNotify?.(`Transcrição concluída: "${completedTitles[0]}".`)
      } else if (completedTitles.length > 1) {
        onNotify?.(
          `${completedTitles.length} transcrições concluídas com sucesso.`,
        )
      }
    },
  })

  const normalizedQuery = query.trim().toLowerCase()

  const visibleJobs = jobs.filter((job) => {
    const matchesStatus =
      jobStatusFilter === "Todos" || job.status === jobStatusFilter
    const matchesQuery =
      !normalizedQuery ||
      job.mediaTitle.toLowerCase().includes(normalizedQuery) ||
      job.provider.toLowerCase().includes(normalizedQuery)
    return matchesStatus && matchesQuery
  })

  const visibleTranscripts = transcripts.filter(
    (tr) =>
      !normalizedQuery ||
      tr.title.toLowerCase().includes(normalizedQuery) ||
      tr.segments.some(
        (seg) =>
          seg.text.toLowerCase().includes(normalizedQuery) ||
          seg.speaker.toLowerCase().includes(normalizedQuery),
      ),
  )

  return (
    <>
      <PageHeader
        eyebrow="TRANSCRIÇÕES"
        title="Transcrições com diarização"
        description="Solicite transcrições em português (pt-BR), acompanhe o processamento assíncrono em tempo real e consulte os trechos por falante."
        action={
          <div className="form-actions">
            <Button
              variant="secondary"
              icon="mic"
              onClick={() => setRequestModalOpen(true)}
            >
              Solicitar transcrição
            </Button>
            <Button icon="plus" onClick={() => onNavigate("create")}>
              Gerar documento
            </Button>
          </div>
        }
      />

      <section className="panel" style={{ marginBottom: "18px" }}>
        {hasActiveJobs && (
          <div
            className="realtime-banner"
            role="status"
            aria-live="polite"
            aria-atomic="true"
          >
            <span className="realtime-banner__pulse">
              <span className="realtime-banner__dot" aria-hidden="true" />
              Acompanhando transcrições em tempo real (SSE/Polling)...
            </span>
            <small>Notificação automática ao concluir</small>
          </div>
        )}

        <div className="panel__header">
          <div>
            <h2>Fila e acompanhamento de transcrições</h2>
            <p>
              Acompanhamento de transcrições em português (pt-BR) com
              diarização.
            </p>
          </div>
        </div>

        <div className="toolbar">
          <div className="toolbar__controls">
            <label className="search" style={{ width: "320px" }}>
              <Icon name="search" size={17} />
              <input
                aria-label="Buscar em transcrições por título, falante ou trecho"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Buscar por título, falante ou trecho..."
              />
            </label>
          </div>
          <div
            className="filter-tabs"
            role="group"
            aria-label="Filtrar jobs de transcrição por status"
          >
            {JOB_STATUS_FILTERS.map((item) => (
              <button
                type="button"
                className={jobStatusFilter === item ? "active" : ""}
                aria-pressed={jobStatusFilter === item}
                onClick={() => setJobStatusFilter(item)}
                key={item}
              >
                {item}
              </button>
            ))}
          </div>
        </div>

        <DataTable
          caption="Jobs de transcrição da instituição"
          headers={[
            "Gravação",
            "Idioma / Provedor",
            "Solicitado por",
            "Atualizado",
            "Status",
            "Ações",
          ]}
          hasRows={visibleJobs.length > 0}
          emptyState={
            <EmptyState
              icon="mic"
              title="Nenhuma solicitação de transcrição"
              description="Solicite a transcrição de uma gravação pronta para acompanhar o progresso aqui."
              action={
                <Button icon="mic" onClick={() => setRequestModalOpen(true)}>
                  Solicitar transcrição
                </Button>
              }
            />
          }
        >
          {visibleJobs.map((job) => {
            const isActive =
              job.status === "Na fila" || job.status === "Em processamento"
            const isRetryable =
              job.status === "Falhou" || job.status === "Cancelado"

            return (
              <tr key={job.id}>
                <td>
                  <strong>{job.mediaTitle}</strong>
                </td>
                <td>
                  {job.language} · {job.provider}
                </td>
                <td>
                  {users.find((u) => u.id === job.requestedBy)?.name ||
                    "Usuário"}
                </td>
                <td>{formatDateTime(job.updatedAt)}</td>
                <td>
                  <div className="media-status-cell">
                    <Badge status={job.status} />
                    {isActive && (
                      <>
                        <div
                          className="upload-progress"
                          role="progressbar"
                          aria-label={`Progresso da transcrição de ${job.mediaTitle}`}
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
                    {job.errorMessage && (
                      <small className="field__error">{job.errorMessage}</small>
                    )}
                  </div>
                </td>
                <td>
                  <div className="media-actions">
                    {isActive && (
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() => onCancelTranscriptionJob?.(job.id)}
                        aria-label={`Cancelar transcrição de ${job.mediaTitle}`}
                        title="Cancelar transcrição"
                      >
                        <Icon name="close" size={16} />
                      </button>
                    )}
                    {job.status === "Concluído" && job.transcriptId && (
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() =>
                          setActiveEditorTranscriptId(job.transcriptId ?? null)
                        }
                        aria-label={`Abrir transcrição de ${job.mediaTitle}`}
                        title="Abrir no editor"
                      >
                        <Icon name="file" size={16} />
                      </button>
                    )}
                    {isRetryable && (
                      <button
                        type="button"
                        className="icon-button"
                        onClick={() => onRetryTranscriptionJob?.(job.id)}
                        aria-label={`Reprocessar transcrição de ${job.mediaTitle}`}
                        title="Reprocessar transcrição"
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

      {activeEditorTranscriptId && !activeEditorTranscript && editorLoading && (
        <section
          className="panel"
          role="status"
          aria-live="polite"
          style={{ marginBottom: "18px" }}
        >
          <p className="muted">Carregando transcrição...</p>
        </section>
      )}

      {activeEditorTranscript && (
        <div style={{ marginBottom: "18px" }}>
          <TranscriptEditorPanel
            key={activeEditorTranscript.id}
            {...editorExtras}
            transcript={activeEditorTranscript}
            mediaItem={media.find(
              (m) => m.id === activeEditorTranscript.mediaId,
            )}
            currentUser={currentUser}
            onClose={() => setActiveEditorTranscriptId(null)}
            onUpdateSegment={(transcriptId, segmentId, text, speaker) =>
              onUpdateSegment?.(transcriptId, segmentId, text, speaker)
            }
            onRenameSpeaker={(transcriptId, oldSpeaker, newSpeaker) =>
              onRenameSpeaker?.(transcriptId, oldSpeaker, newSpeaker)
            }
            onExport={(transcriptId, format, fileName) =>
              onExportTranscript?.(transcriptId, format, fileName)
            }
          />
        </div>
      )}

      {visibleTranscripts.map((transcript) => (
        <section
          className="panel"
          key={transcript.id}
          style={{ marginBottom: "18px" }}
        >
          <div className="panel__header">
            <div>
              <h2>{transcript.title}</h2>
              <p>
                Idioma: {transcript.language} · {transcript.speakersCount}{" "}
                falantes
                {transcript.segmentsCount !== undefined &&
                  ` · ${transcript.segmentsCount} trechos`}{" "}
                · Atualizado em {formatDate(transcript.updatedAt)}
              </p>
            </div>
            <Button
              variant="secondary"
              icon="play"
              onClick={() => setActiveEditorTranscriptId(transcript.id)}
            >
              Abrir editor sincronizado
            </Button>
          </div>
          <div className="timeline" hidden={!transcript.segments.length}>
            {transcript.segments.map((segment) => (
              <div className="timeline__item" key={segment.id}>
                <span className="timeline__dot" />
                <div>
                  <strong>
                    {segment.speaker} ({segment.startTime} – {segment.endTime})
                  </strong>
                  <p>{segment.text}</p>
                  <small>
                    Confiança: {Math.round(segment.confidence * 100)}%
                  </small>
                </div>
              </div>
            ))}
          </div>
        </section>
      ))}

      {!visibleTranscripts.length && (
        <section className="panel">
          <EmptyState
            icon="mic"
            title="Nenhuma transcrição encontrada"
            description="Ajuste a busca ou solicite a transcrição de uma gravação na biblioteca de mídias."
          />
        </section>
      )}

      {requestModalOpen && (
        <RequestTranscriptionModal
          media={media}
          apiMode={apiMode}
          initialMediaId={initialRequestMediaId}
          onSubmit={(mediaId, provider, options) =>
            onRequestTranscription?.(mediaId, provider, options)
          }
          onClose={() => setRequestModalOpen(false)}
        />
      )}
    </>
  )
}
