import { useMemo, useRef, useState } from "react"
import { Icon } from "@/components/Icon"
import { Button } from "@/components/ui"
import { docflowApi, inferMediaKind } from "@/lib/mock-api"
import type { MediaItem, TranscriptItem, User } from "@/lib/types"
import {
  type TranscriptExportFormat,
  buildTranscriptExport,
  computeVirtualWindow,
  findActiveSegmentId,
  getUniqueSpeakers,
  isLowConfidence,
  parseTimestampToSeconds,
} from "./transcript-utils"

const VIEWPORT_HEIGHT_PX = 440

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
}

export function TranscriptEditorPanel({
  transcript,
  mediaItem,
  currentUser,
  onClose,
  onUpdateSegment,
  onRenameSpeaker,
  onExport,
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

  const speakers = useMemo(
    () => getUniqueSpeakers(transcript.segments),
    [transcript.segments],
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

  const signedMediaUrl = docflowApi.getSignedMediaUrl(
    currentUser,
    transcript.mediaId,
    "preview",
  )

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

  const handleExport = (format: TranscriptExportFormat) => {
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
          <span className="eyebrow">
            EDITOR SINCRONIZADO (RF-11, RF-12, RF-14)
          </span>
          <h2>{transcript.title}</h2>
          <p>
            Idioma: {transcript.language} · {speakers.length} falantes ·{" "}
            {transcript.segments.length} trechos · {lowConfidenceCount} com
            baixa confiança
          </p>
        </div>
        <div className="form-actions">
          <Button
            variant="secondary"
            icon="download"
            onClick={() => handleExport("txt")}
          >
            Exportar TXT
          </Button>
          <Button
            variant="secondary"
            icon="download"
            onClick={() => handleExport("docx")}
          >
            Exportar DOCX
          </Button>
          <Button
            variant="secondary"
            icon="download"
            onClick={() => handleExport("srt")}
          >
            Exportar SRT
          </Button>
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
            <h3>Falantes identificados (RF-11)</h3>
            <p className="muted">
              Renomear um falante propaga automaticamente para todos os seus
              trechos (RN-17).
            </p>
            <div className="transcript-speakers__list">
              {speakers.map((speaker) => (
                <div className="transcript-speaker-row" key={speaker}>
                  {renamingSpeaker === speaker ? (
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
                      <button
                        type="button"
                        className="text-link"
                        onClick={() => startRenamingSpeaker(speaker)}
                        aria-label={`Renomear falante ${speaker}`}
                      >
                        Renomear
                      </button>
                    </>
                  )}
                </div>
              ))}
            </div>
          </div>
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
        </div>
      </div>
    </section>
  )
}
