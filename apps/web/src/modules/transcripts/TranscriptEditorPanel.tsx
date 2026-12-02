import { useEffect, useMemo, useRef, useState } from "react"
import { Icon } from "@/components/Icon"
import { Button } from "@/components/ui"
import { formatDateTime } from "@/lib/formatters"
import { docflowApi, inferMediaKind } from "@/lib/mock-api"
import type {
  MediaItem,
  TranscriptEditEntry,
  TranscriptItem,
  User,
} from "@/lib/types"
import {
  type TranscriptExportFormat,
  buildTranscriptExport,
  computeVirtualWindow,
  findActiveSegmentId,
  getUniqueSpeakers,
  isLowConfidence,
  parseTimestampToSeconds,
} from "./transcript-utils"
import { NO_SPEAKER_LABEL } from "./transcripts-api"

const VIEWPORT_HEIGHT_PX = 440
const MOCK_EXPORT_FORMATS: TranscriptExportFormat[] = ["txt", "docx", "srt"]
const API_EXPORT_FORMATS: TranscriptExportFormat[] = [
  "txt",
  "docx",
  "srt",
  "vtt",
]

export interface TranscriptEditorPanelProps {
  transcript: TranscriptItem
  mediaItem?: MediaItem
  currentUser: User
  onClose: () => void
  onUpdateSegment: (
    transcriptId: string,
    segmentId: string,
    text: string,
    speaker: string,
  ) => void
  onRenameSpeaker: (
    transcriptId: string,
    oldSpeaker: string,
    newSpeaker: string,
  ) => void
  onExport?: (
    transcriptId: string,
    format: TranscriptExportFormat,
    fileName: string,
  ) => void
  /** Exporta pelo servidor (API, FE-19). Sem ela, o arquivo é gerado no navegador. */
  onExportFile?: (format: TranscriptExportFormat) => void
  /** Resolve a URL assinada do player (API). Sem ela, usa o `mock-api`. */
  resolveMediaUrl?: () => Promise<string>
  /** Trechos paginados na API: há mais trechos a carregar. */
  hasMoreSegments?: boolean
  loadingMoreSegments?: boolean
  onLoadMoreSegments?: () => void
  /** Mescla o falante de origem no de destino (API). */
  onMergeSpeakers?: (
    transcriptId: string,
    sourceSpeaker: string,
    targetSpeaker: string,
  ) => void
  /** Histórico de edições (`GET /transcripts/{id}/edits`). */
  edits?: TranscriptEditEntry[]
  resolveEditorName?: (editorId: string) => string
}

export function TranscriptEditorPanel({
  transcript,
  mediaItem,
  currentUser,
  onClose,
  onUpdateSegment,
  onRenameSpeaker,
  onExport,
  onExportFile,
  resolveMediaUrl,
  hasMoreSegments = false,
  loadingMoreSegments = false,
  onLoadMoreSegments,
  onMergeSpeakers,
  edits,
  resolveEditorName,
}: TranscriptEditorPanelProps) {
  const mediaRef = useRef<HTMLMediaElement | null>(null)
  const [activeSegmentId, setActiveSegmentId] = useState<string | null>(
    transcript.segments[0]?.id ?? null,
  )
  const [currentTimeSec, setCurrentTimeSec] = useState(0)
  const [onlyLowConfidence, setOnlyLowConfidence] = useState(false)
  const [scrollTop, setScrollTop] = useState(0)

  // Estado de edição inline de trecho
  const [editingSegmentId, setEditingSegmentId] = useState<string | null>(null)
  const [draftText, setDraftText] = useState("")
  const [draftSpeaker, setDraftSpeaker] = useState("")

  // Estado de renomeação de falante com propagação
  const [renamingSpeaker, setRenamingSpeaker] = useState<string | null>(null)
  const [newSpeakerName, setNewSpeakerName] = useState("")

  // Mesclagem de falantes (API)
  const [mergingSpeaker, setMergingSpeaker] = useState<string | null>(null)
  const [mergeTarget, setMergeTarget] = useState("")

  // URL assinada do player resolvida pela API
  const resolveMediaUrlRef = useRef(resolveMediaUrl)
  resolveMediaUrlRef.current = resolveMediaUrl
  const usesApiMediaUrl = Boolean(resolveMediaUrl)
  const [apiMediaUrl, setApiMediaUrl] = useState<string | undefined>()
  const [mediaUrlError, setMediaUrlError] = useState("")

  useEffect(() => {
    const resolve = resolveMediaUrlRef.current
    if (!usesApiMediaUrl || !resolve) return
    let active = true
    setApiMediaUrl(undefined)
    setMediaUrlError("")
    resolve()
      .then((url) => {
        if (active) setApiMediaUrl(url)
      })
      .catch((error: unknown) => {
        if (!active) return
        setMediaUrlError(
          error instanceof Error
            ? error.message
            : "Não foi possível carregar a mídia.",
        )
      })
    return () => {
      active = false
    }
  }, [usesApiMediaUrl, transcript.mediaId])

  const speakers = useMemo(() => {
    if (!transcript.speakers) return getUniqueSpeakers(transcript.segments)
    const names = transcript.speakers.map((speaker) => speaker.name)
    if (
      transcript.segments.some(
        (segment) => segment.speaker === NO_SPEAKER_LABEL,
      )
    ) {
      names.push(NO_SPEAKER_LABEL)
    }
    return names
  }, [transcript.segments, transcript.speakers])

  const renamableSpeakers = transcript.speakers
    ? speakers.filter((speaker) => speaker !== NO_SPEAKER_LABEL)
    : speakers
  const exportFormats = onExportFile ? API_EXPORT_FORMATS : MOCK_EXPORT_FORMATS
  const totalSegments = Math.max(
    transcript.segmentsCount ?? 0,
    transcript.segments.length,
  )

  const lowConfidenceCount = useMemo(
    () => transcript.segments.filter((seg) => isLowConfidence(seg)).length,
    [transcript.segments],
  )

  const filteredSegments = useMemo(
    () =>
      onlyLowConfidence
        ? transcript.segments.filter((seg) => isLowConfidence(seg))
        : transcript.segments,
    [onlyLowConfidence, transcript.segments],
  )

  const virtualWindow = useMemo(
    () =>
      computeVirtualWindow(
        filteredSegments.length,
        scrollTop,
        VIEWPORT_HEIGHT_PX,
      ),
    [filteredSegments.length, scrollTop],
  )

  const renderedSegments = filteredSegments.slice(
    virtualWindow.startIndex,
    virtualWindow.endIndex,
  )

  const mediaKind = mediaItem
    ? mediaItem.kind || inferMediaKind(mediaItem.fileName, mediaItem.mimeType)
    : "Vídeo"

  const signedMediaUrl = usesApiMediaUrl
    ? apiMediaUrl
    : docflowApi.getSignedMediaUrl(currentUser, transcript.mediaId, "preview")

  const handleSeekToSegment = (segmentId: string, startTime: string) => {
    const targetSec = parseTimestampToSeconds(startTime)
    setActiveSegmentId(segmentId)
    setCurrentTimeSec(targetSec)
    if (mediaRef.current) {
      mediaRef.current.currentTime = targetSec
    }
  }

  const handleTimeUpdate = () => {
    const current = mediaRef.current?.currentTime ?? 0
    setCurrentTimeSec(current)
    const matched = findActiveSegmentId(transcript.segments, current)
    if (matched) {
      setActiveSegmentId(matched)
    }
  }

  const startEditingSegment = (
    segmentId: string,
    text: string,
    speaker: string,
  ) => {
    setEditingSegmentId(segmentId)
    setDraftText(text)
    setDraftSpeaker(speaker)
  }

  const saveSegmentEdit = (segmentId: string) => {
    onUpdateSegment(transcript.id, segmentId, draftText, draftSpeaker)
    setEditingSegmentId(null)
  }

  const startRenamingSpeaker = (speaker: string) => {
    setRenamingSpeaker(speaker)
    setNewSpeakerName(speaker)
  }

  const submitSpeakerRename = () => {
    if (!renamingSpeaker || !newSpeakerName.trim()) return
    onRenameSpeaker(transcript.id, renamingSpeaker, newSpeakerName.trim())
    setRenamingSpeaker(null)
    setNewSpeakerName("")
  }

  const startMergingSpeaker = (speaker: string) => {
    setMergingSpeaker(speaker)
    setMergeTarget(
      renamableSpeakers.find((candidate) => candidate !== speaker) ?? "",
    )
  }

  const submitSpeakerMerge = () => {
    if (!mergingSpeaker || !mergeTarget || mergeTarget === mergingSpeaker) {
      return
    }
    onMergeSpeakers?.(transcript.id, mergingSpeaker, mergeTarget)
    setMergingSpeaker(null)
    setMergeTarget("")
  }

  const handleExport = (format: TranscriptExportFormat) => {
    if (onExportFile) {
      onExportFile(format)
      return
    }
    const artifact = buildTranscriptExport(transcript, format)
    if (typeof URL.createObjectURL === "function") {
      const blob = new Blob([artifact.content], { type: artifact.mimeType })
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement("a")
      anchor.href = url
      anchor.download = artifact.fileName
      anchor.click()
      URL.revokeObjectURL(url)
    }
    onExport?.(transcript.id, format, artifact.fileName)
  }

  return (
    <section
      className="panel transcript-editor"
      aria-label={`Editor de transcrição: ${transcript.title}`}
    >
      <div className="panel__header">
        <div>
          <span className="eyebrow">EDITOR SINCRONIZADO</span>
          <h2>{transcript.title}</h2>
          <p>
            Idioma: {transcript.language} · {renamableSpeakers.length} falantes
            ·{" "}
            {totalSegments > transcript.segments.length
              ? `${transcript.segments.length} de ${totalSegments} trechos carregados`
              : `${transcript.segments.length} trechos`}{" "}
            · {lowConfidenceCount} com baixa confiança
          </p>
        </div>
        <div className="form-actions">
          {exportFormats.map((format) => (
            <Button
              key={format}
              variant="secondary"
              icon="download"
              onClick={() => handleExport(format)}
            >
              Exportar {format.toUpperCase()}
            </Button>
          ))}
          <Button variant="secondary" icon="close" onClick={onClose}>
            Fechar editor
          </Button>
        </div>
      </div>

      <div className="transcript-editor__layout">
        <div className="transcript-editor__sidebar">
          <div className="transcript-editor__player-box">
            {mediaKind === "Áudio" ? (
              <audio
                ref={(node) => {
                  mediaRef.current = node
                }}
                controls
                className="media-preview__audio"
                aria-label={`Player sincronizado de ${transcript.title}`}
                src={signedMediaUrl}
                onTimeUpdate={handleTimeUpdate}
              >
                Seu navegador não suporta reprodução de áudio.
              </audio>
            ) : (
              <video
                ref={(node) => {
                  mediaRef.current = node
                }}
                controls
                className="media-preview__player"
                aria-label={`Player sincronizado de ${transcript.title}`}
                src={signedMediaUrl}
                onTimeUpdate={handleTimeUpdate}
              >
                Seu navegador não suporta reprodução de vídeo.
              </video>
            )}
            {mediaUrlError && (
              <small className="field__error" role="alert">
                {mediaUrlError}
              </small>
            )}
            <small className="muted" data-testid="editor-current-time">
              Posição atual do player: {Math.floor(currentTimeSec)}s · Clique em
              um trecho para sincronizar
            </small>
          </div>

          <div
            className="transcript-speakers"
            role="region"
            aria-label="Falantes identificados"
          >
            <h3>Falantes identificados</h3>
            <p className="muted">
              Renomear um falante propaga automaticamente para todos os seus
              trechos.
            </p>
            <div className="transcript-speakers__list">
              {speakers.map((speaker) => (
                <div className="transcript-speaker-row" key={speaker}>
                  {mergingSpeaker === speaker ? (
                    <div className="transcript-speaker-row__edit">
                      <select
                        className="input"
                        aria-label={`Mesclar ${speaker} em`}
                        value={mergeTarget}
                        onChange={(event) => setMergeTarget(event.target.value)}
                      >
                        {renamableSpeakers
                          .filter((candidate) => candidate !== speaker)
                          .map((candidate) => (
                            <option key={candidate} value={candidate}>
                              {candidate}
                            </option>
                          ))}
                      </select>
                      <Button onClick={submitSpeakerMerge}>Mesclar</Button>
                      <Button
                        variant="secondary"
                        onClick={() => setMergingSpeaker(null)}
                      >
                        Cancelar
                      </Button>
                    </div>
                  ) : renamingSpeaker === speaker ? (
                    <div className="transcript-speaker-row__edit">
                      <input
                        className="input"
                        aria-label={`Novo nome para ${speaker}`}
                        value={newSpeakerName}
                        onChange={(event) =>
                          setNewSpeakerName(event.target.value)
                        }
                      />
                      <Button onClick={submitSpeakerRename}>Aplicar</Button>
                      <Button
                        variant="secondary"
                        onClick={() => setRenamingSpeaker(null)}
                      >
                        Cancelar
                      </Button>
                    </div>
                  ) : (
                    <>
                      <span>
                        <strong>{speaker}</strong>
                        <small className="muted">
                          {" "}
                          (
                          {
                            transcript.segments.filter(
                              (s) => s.speaker === speaker,
                            ).length
                          }{" "}
                          trechos)
                        </small>
                      </span>
                      {renamableSpeakers.includes(speaker) && (
                        <button
                          type="button"
                          className="text-link"
                          onClick={() => startRenamingSpeaker(speaker)}
                          aria-label={`Renomear falante ${speaker}`}
                        >
                          Renomear
                        </button>
                      )}
                      {onMergeSpeakers &&
                        renamableSpeakers.includes(speaker) &&
                        renamableSpeakers.length > 1 && (
                          <button
                            type="button"
                            className="text-link"
                            onClick={() => startMergingSpeaker(speaker)}
                            aria-label={`Mesclar falante ${speaker}`}
                          >
                            Mesclar
                          </button>
                        )}
                    </>
                  )}
                </div>
              ))}
            </div>
          </div>

          {edits && (
            <div
              className="transcript-speakers"
              role="region"
              aria-label="Histórico de edições"
            >
              <h3>Histórico de edições</h3>
              {edits.length === 0 ? (
                <p className="muted">Nenhuma edição registrada.</p>
              ) : (
                <ol className="transcript-speakers__list">
                  {edits.map((edit) => (
                    <li className="transcript-speaker-row" key={edit.id}>
                      <span>
                        <strong>Versão {edit.version}</strong> · {edit.summary}
                        <small className="muted">
                          {" "}
                          {resolveEditorName?.(edit.editorId) ?? "Usuário"} ·{" "}
                          {formatDateTime(edit.createdAt)}
                        </small>
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          )}
        </div>

        <div className="transcript-editor__segments-col">
          <div className="transcript-editor__toolbar">
            <label
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "8px",
                fontSize: "13px",
                cursor: "pointer",
              }}
            >
              <input
                type="checkbox"
                checked={onlyLowConfidence}
                onChange={(event) => {
                  setOnlyLowConfidence(event.target.checked)
                  setScrollTop(0)
                }}
              />
              <span>Somente baixa confiança ({lowConfidenceCount})</span>
            </label>
            {virtualWindow.isVirtualized && (
              <small className="muted" data-testid="virtualization-indicator">
                Lista virtualizada: exibindo {virtualWindow.startIndex + 1}–
                {virtualWindow.endIndex} de {filteredSegments.length} trechos
              </small>
            )}
          </div>

          <div
            className="transcript-segments-viewport"
            data-virtualized={virtualWindow.isVirtualized ? "true" : "false"}
            style={{ maxHeight: `${VIEWPORT_HEIGHT_PX}px` }}
            onScroll={(event) => setScrollTop(event.currentTarget.scrollTop)}
            role="region"
            aria-label="Lista de trechos da transcrição"
            tabIndex={0}
          >
            <div
              style={{
                paddingTop: `${virtualWindow.paddingTop}px`,
                paddingBottom: `${virtualWindow.paddingBottom}px`,
              }}
            >
              {renderedSegments.map((segment) => {
                const isActive = activeSegmentId === segment.id
                const lowConf = isLowConfidence(segment)
                const isEditing = editingSegmentId === segment.id

                return (
                  <article
                    key={segment.id}
                    className={`transcript-segment ${
                      isActive ? "transcript-segment--active" : ""
                    } ${
                      lowConf ? "transcript-segment--low-confidence" : ""
                    }`.trim()}
                    aria-current={isActive ? "true" : undefined}
                    data-low-confidence={lowConf ? "true" : "false"}
                  >
                    <div className="transcript-segment__header">
                      <button
                        type="button"
                        className="transcript-segment__timestamp"
                        onClick={() =>
                          handleSeekToSegment(segment.id, segment.startTime)
                        }
                        aria-label={`Ir para ${segment.startTime} — ${segment.speaker}`}
                      >
                        <Icon name="play" size={13} />
                        <span>
                          {segment.startTime} – {segment.endTime}
                        </span>
                      </button>

                      <strong>{segment.speaker}</strong>

                      {lowConf ? (
                        <span
                          className="confidence-pill confidence-pill--low"
                          role="status"
                        >
                          Baixa confiança (
                          {Math.round(segment.confidence * 100)}
                          %)
                        </span>
                      ) : (
                        <small className="muted">
                          Confiança: {Math.round(segment.confidence * 100)}%
                        </small>
                      )}

                      {!isEditing && (
                        <button
                          type="button"
                          className="text-link"
                          onClick={() =>
                            startEditingSegment(
                              segment.id,
                              segment.text,
                              segment.speaker,
                            )
                          }
                          aria-label={`Editar trecho ${segment.startTime}`}
                        >
                          Editar
                        </button>
                      )}
                    </div>

                    {isEditing ? (
                      <div className="transcript-segment__editor">
                        <label className="field">
                          <span className="field__label">
                            Falante do trecho
                          </span>
                          <select
                            className="input"
                            aria-label="Selecionar falante do trecho"
                            value={draftSpeaker}
                            onChange={(event) =>
                              setDraftSpeaker(event.target.value)
                            }
                          >
                            {speakers.map((sp) => (
                              <option key={sp} value={sp}>
                                {sp}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="field">
                          <span className="field__label">Texto do trecho</span>
                          <textarea
                            className="input textarea"
                            aria-label="Texto do trecho"
                            rows={3}
                            value={draftText}
                            onChange={(event) =>
                              setDraftText(event.target.value)
                            }
                          />
                        </label>
                        <div className="form-actions">
                          <Button
                            variant="secondary"
                            onClick={() => setEditingSegmentId(null)}
                          >
                            Cancelar
                          </Button>
                          <Button
                            icon="check"
                            onClick={() => saveSegmentEdit(segment.id)}
                          >
                            Salvar trecho
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <p className="transcript-segment__text">{segment.text}</p>
                    )}
                  </article>
                )
              })}
            </div>
          </div>
          {hasMoreSegments && onLoadMoreSegments && (
            <div className="form-actions" style={{ marginTop: "12px" }}>
              <small className="muted">
                Exibindo {transcript.segments.length} de {totalSegments} trechos
              </small>
              <Button
                variant="secondary"
                icon="refresh"
                disabled={loadingMoreSegments}
                onClick={onLoadMoreSegments}
              >
                {loadingMoreSegments
                  ? "Carregando trechos..."
                  : "Carregar mais trechos"}
              </Button>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}
