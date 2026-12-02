import { docflowTypedApi } from "@/lib/api-client"
import type {
  JobResponse,
  SegmentResponse,
  TranscriptEditResponse,
  TranscriptSegmentsResponse,
  TranscriptSummaryResponse,
} from "@/lib/api-schema.gen"
import type {
  MediaItem,
  TranscriptEditEntry,
  TranscriptItem,
  TranscriptSegment,
  TranscriptionJob,
  TranscriptionJobStatus,
} from "@/lib/types"
import { triggerBrowserDownload } from "@/modules/media/media-api"
import type { TranscriptExportFormat } from "./transcript-utils"

/** Integração das transcrições com a API real (FE-19), no padrão de `media-api.ts`. */

/** Nome exibido para trechos sem falante atribuído. */
export const NO_SPEAKER_LABEL = "Sem falante"

/** A API aceita no máximo 200 trechos por página (`GET /transcripts/{id}/segments`). */
export const SEGMENTS_PAGE_SIZE = 200

/** A API aceita no máximo 100 transcrições por página (`GET /transcripts`). */
const TRANSCRIPTS_PAGE_SIZE = 100

/** A API aceita no máximo 200 jobs por página (`GET /jobs`). */
const JOBS_PAGE_LIMIT = 200

export const TRANSCRIPT_LANGUAGES = [
  { value: "pt-BR", label: "Português (Brasil)" },
  { value: "en-US", label: "Inglês (EUA)" },
  { value: "es-ES", label: "Espanhol" },
] as const

/** Chaves de cache por usuário: trocar de conta na mesma aba não reaproveita dados. */
export const transcriptQueryKeys = {
  all: (userId: string) => ["api", "transcripts", userId] as const,
  list: (userId: string) => ["api", "transcripts", userId, "list"] as const,
  jobs: (userId: string) => ["api", "transcripts", userId, "jobs"] as const,
  detail: (userId: string, transcriptId: string) =>
    ["api", "transcripts", userId, "detail", transcriptId] as const,
  edits: (userId: string, transcriptId: string) =>
    ["api", "transcripts", userId, "edits", transcriptId] as const,
}

const JOB_STATUS_LABELS: Record<JobResponse["state"], TranscriptionJobStatus> =
  {
    QUEUED: "Na fila",
    PROCESSING: "Em processamento",
    COMPLETED: "Concluído",
    FAILED: "Falhou",
    CANCELED: "Cancelado",
  }

function titleFromFileName(fileName: string): string {
  return fileName.replace(/\.[^/.]+$/, "") || fileName
}

export function formatMilliseconds(milliseconds: number): string {
  const totalSeconds = Math.max(0, Math.floor(milliseconds / 1000))
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  return [hours, minutes, seconds]
    .map((value) => String(value).padStart(2, "0"))
    .join(":")
}

export function mapApiSegment(segment: SegmentResponse): TranscriptSegment {
  return {
    id: segment.id,
    speaker: segment.speaker?.name ?? NO_SPEAKER_LABEL,
    speakerId: segment.speaker_id ?? null,
    startTime: formatMilliseconds(segment.start_ms),
    endTime: formatMilliseconds(segment.end_ms),
    text: segment.text,
    // Sem confiança informada pelo provedor, o trecho não é marcado como duvidoso.
    confidence: segment.confidence ?? 1,
  }
}

export function mapApiTranscriptSummary(
  summary: TranscriptSummaryResponse,
  institutionId: string,
): TranscriptItem {
  return {
    id: summary.id,
    institutionId,
    mediaId: summary.media_id,
    title: titleFromFileName(summary.media_filename),
    language: summary.language,
    speakersCount: summary.speakers_count,
    segmentsCount: summary.segments_count,
    updatedAt: summary.updated_at,
    version: summary.version,
    segments: [],
  }
}

export interface ApiTranscriptDetail {
  transcript: TranscriptItem
  page: number
  totalPages: number
}

export function mapApiSegmentsPage(
  response: TranscriptSegmentsResponse,
  base: Pick<TranscriptItem, "institutionId" | "title" | "updatedAt">,
  previous?: TranscriptSegment[],
): ApiTranscriptDetail {
  const { transcript } = response
  return {
    transcript: {
      id: transcript.id,
      institutionId: base.institutionId,
      mediaId: transcript.media_id,
      title: base.title,
      language: transcript.language,
      version: transcript.version,
      speakers: transcript.speakers.map((speaker) => ({
        id: speaker.id,
        name: speaker.name,
      })),
      speakersCount: transcript.speakers.length,
      segmentsCount: response.total,
      updatedAt: base.updatedAt,
      segments: [...(previous ?? []), ...response.items.map(mapApiSegment)],
    },
    page: response.page,
    totalPages: response.total_pages,
  }
}

export function mapApiTranscriptionJob(
  job: JobResponse,
  media: MediaItem[],
  transcripts: TranscriptItem[],
): TranscriptionJob {
  const mediaItem = media.find((item) => item.id === job.resource_id)
  const transcript =
    job.state === "COMPLETED"
      ? (transcripts.find(
          (item) => item.id === mediaItem?.latestTranscriptId,
        ) ?? transcripts.find((item) => item.mediaId === job.resource_id))
      : undefined
  return {
    id: job.id,
    institutionId: job.institution_id,
    mediaId: job.resource_id,
    mediaTitle: mediaItem?.title ?? transcript?.title ?? "Mídia",
    // O job não expõe o idioma solicitado; quando concluído, usa o da transcrição.
    language: transcript?.language ?? "—",
    provider: "Provedor configurado na instituição",
    diarization: true,
    status: JOB_STATUS_LABELS[job.state],
    progressPercent: job.progress_percent,
    requestedBy: "",
    createdAt: job.created_at,
    updatedAt: job.updated_at,
    transcriptId: transcript?.id,
    errorMessage: job.error ?? undefined,
  }
}

interface RenameDetails {
  from?: string
  to?: string
}

function describeEdit(edit: TranscriptEditResponse): string {
  const details = edit.details as Record<string, unknown>
  if (edit.action === "transcript.segment_updated") {
    const changes = (details.changes ?? {}) as Record<string, unknown>
    const parts: string[] = []
    if ("text" in changes) parts.push("texto")
    if ("speaker_id" in changes) parts.push("falante")
    return parts.length
      ? `Trecho editado (${parts.join(" e ")})`
      : "Trecho editado"
  }
  if (edit.action === "transcript.speaker_renamed") {
    const name = (details.name ?? {}) as RenameDetails
    return `Falante renomeado: "${name.from ?? "?"}" → "${name.to ?? "?"}"`
  }
  if (edit.action === "transcript.speakers_merged") {
    const segments = Array.isArray(details.segment_ids)
      ? details.segment_ids.length
      : 0
    return `Falantes mesclados (${segments} trechos reatribuídos)`
  }
  return edit.action
}

export function mapApiTranscriptEdit(
  edit: TranscriptEditResponse,
): TranscriptEditEntry {
  return {
    id: edit.id,
    version: edit.version,
    action: edit.action,
    editorId: edit.editor_id,
    createdAt: edit.created_at,
    summary: describeEdit(edit),
  }
}

export async function fetchApiTranscripts(
  institutionId: string,
): Promise<TranscriptItem[]> {
  const items: TranscriptSummaryResponse[] = []
  let page = 1
  let totalPages = 1
  do {
    const response = await docflowTypedApi.transcripts.listTranscripts({
      page,
      page_size: TRANSCRIPTS_PAGE_SIZE,
    })
    items.push(...response.items)
    totalPages = response.total_pages
    page += 1
  } while (page <= totalPages)
  return items.map((item) => mapApiTranscriptSummary(item, institutionId))
}

export async function fetchApiTranscriptionJobs(): Promise<JobResponse[]> {
  const response = await docflowTypedApi.jobs.listJobs({
    job_type: "TRANSCRIPTION",
    limit: JOBS_PAGE_LIMIT,
  })
  return response.items
}

export async function fetchApiTranscriptSegments(
  transcriptId: string,
  page: number,
  base: Pick<TranscriptItem, "institutionId" | "title" | "updatedAt">,
  previous?: TranscriptSegment[],
): Promise<ApiTranscriptDetail> {
  const response = await docflowTypedApi.transcripts.listSegments(
    transcriptId,
    { page, page_size: SEGMENTS_PAGE_SIZE },
  )
  return mapApiSegmentsPage(response, base, previous)
}

export async function fetchApiTranscriptEdits(
  transcriptId: string,
): Promise<TranscriptEditEntry[]> {
  const response = await docflowTypedApi.transcripts.listEdits(transcriptId)
  return response.items.map(mapApiTranscriptEdit)
}

export interface TranscriptionRequestOptions {
  language: string
  expectedSpeakers?: number
}

function newIdempotencyKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export function requestApiTranscription(
  mediaId: string,
  options: TranscriptionRequestOptions,
  idempotencyKey: string = newIdempotencyKey(),
): Promise<JobResponse> {
  return docflowTypedApi.transcripts.requestTranscription(
    mediaId,
    {
      language: options.language,
      expected_speakers: options.expectedSpeakers ?? null,
    },
    idempotencyKey,
  )
}

/** Resolve o falante da API pelo nome exibido no editor. */
export function resolveSpeakerId(
  transcript: TranscriptItem,
  speakerName: string,
): string | null | undefined {
  if (speakerName === NO_SPEAKER_LABEL) return null
  return transcript.speakers?.find((speaker) => speaker.name === speakerName)
    ?.id
}

function slugify(value: string): string {
  return value
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
}

export function transcriptExportFileName(
  title: string,
  format: TranscriptExportFormat,
): string {
  return `${slugify(title) || "transcricao"}.${format}`
}

/** Baixa a exportação gerada pela API (requisição autenticada + blob). */
export async function downloadApiTranscriptExport(
  transcript: Pick<TranscriptItem, "id" | "title">,
  format: TranscriptExportFormat,
): Promise<string> {
  const blob = await docflowTypedApi.transcripts.exportTranscript(
    transcript.id,
    format,
  )
  const fileName = transcriptExportFileName(transcript.title, format)
  const url = URL.createObjectURL(blob)
  triggerBrowserDownload(url, fileName)
  // Revoga depois do clique para não interromper o download em alguns navegadores.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  return fileName
}

/**
 * Intenção de navegação vinda da biblioteca de mídias: o roteador do app não
 * preserva query string, então a tela de transcrições consome este valor ao abrir.
 */
export interface TranscriptsNavigationIntent {
  requestMediaId?: string
  openTranscriptId?: string
}

let pendingIntent: TranscriptsNavigationIntent | null = null

export function setTranscriptsNavigationIntent(
  intent: TranscriptsNavigationIntent,
): void {
  pendingIntent = intent
}

/** Lê sem consumir (inicializadores de estado podem rodar duas vezes no StrictMode). */
export function readTranscriptsNavigationIntent(): TranscriptsNavigationIntent | null {
  return pendingIntent
}

export function clearTranscriptsNavigationIntent(): void {
  pendingIntent = null
}
