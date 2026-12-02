import { docflowTypedApi } from "@/lib/api-client"
import type { MediaResponse } from "@/lib/api-schema.gen"
import { inferMediaKind } from "@/lib/mock-api"
import type { MediaItem, MediaStatus } from "@/lib/types"

/** Integração da biblioteca de mídias com a API real (FE-18). */

const STATUS_LABELS: Record<string, MediaStatus> = {
  UPLOADING: "Na fila",
  PROCESSING: "Em processamento",
  READY: "Pronto",
  TRANSCRIBED: "Transcrito",
  FAILED: "Falhou",
  CANCELED: "Cancelado",
}

/** Rótulo da tela para o `status` de mídia da API (busca global e dashboard). */
export function mediaStatusLabel(status: string): MediaStatus {
  return STATUS_LABELS[status] ?? "Em processamento"
}

export const MEDIA_QUERY_KEY = ["api", "media"] as const

/** A API aceita no máximo 200 itens por página (`GET /api/v1/media?limit=`). */
export const MEDIA_PAGE_LIMIT = 200

function titleFromFileName(fileName: string): string {
  return fileName.replace(/\.[^/.]+$/, "") || fileName
}

export function mapApiMedia(media: MediaResponse): MediaItem {
  const latestTranscriptId = media.latest_transcript_id ?? undefined
  const baseStatus = mediaStatusLabel(media.status)
  // A mídia continua `READY` na API; com transcrição concluída, exibe "Transcrito".
  const status =
    baseStatus === "Pronto" && latestTranscriptId ? "Transcrito" : baseStatus
  return {
    id: media.id,
    institutionId: media.institution_id,
    title: titleFromFileName(media.original_filename),
    fileName: media.original_filename,
    kind: inferMediaKind(media.original_filename, media.content_type),
    mimeType: media.content_type,
    // Duração real (ffprobe) quando já extraída; até lá, a declarada no upload.
    durationSeconds: Math.round(
      media.duration_seconds ?? media.declared_duration_seconds,
    ),
    sizeBytes: media.size_bytes,
    status,
    progressPercent: status === "Em processamento" ? 50 : undefined,
    errorMessage: media.validation_error ?? undefined,
    uploadedBy: media.author_id ?? "",
    createdAt: media.created_at,
    latestTranscriptId,
  }
}

export async function fetchApiMedia(): Promise<MediaItem[]> {
  const response = await docflowTypedApi.media.listMedia({
    limit: MEDIA_PAGE_LIMIT,
  })
  return response.items
    .map(mapApiMedia)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
}

export type MediaUrlPurpose = "preview" | "download"

/** URLs assinadas e temporárias do Silo, emitidas pelo detalhe da mídia. */
export async function resolveApiMediaUrl(
  mediaId: string,
  purpose: MediaUrlPurpose,
): Promise<string> {
  const detail = await docflowTypedApi.media.getMedia(mediaId)
  const url = purpose === "preview" ? detail.preview_url : detail.download_url
  if (!url) {
    throw new Error("A mídia ainda não está disponível para visualização.")
  }
  return url
}

/** Dispara o download pelo navegador a partir de uma URL assinada. */
export function triggerBrowserDownload(url: string, fileName: string): void {
  const anchor = document.createElement("a")
  anchor.href = url
  anchor.download = fileName
  anchor.rel = "noopener"
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
}
