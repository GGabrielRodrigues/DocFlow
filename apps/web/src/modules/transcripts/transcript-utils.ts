import type { TranscriptItem, TranscriptSegment } from "@/lib/types"

export const LOW_CONFIDENCE_THRESHOLD = 0.85
export const VIRTUALIZATION_THRESHOLD = 40
export const VIRTUAL_ROW_HEIGHT = 132
export const VIRTUAL_OVERSCAN = 5

export type TranscriptExportFormat = "txt" | "docx" | "srt" | "vtt"

export interface VirtualWindow {
  isVirtualized: boolean
  startIndex: number
  endIndex: number
  paddingTop: number
  paddingBottom: number
}

export function isLowConfidence(segment: TranscriptSegment): boolean {
  return segment.confidence < LOW_CONFIDENCE_THRESHOLD
}

export function parseTimestampToSeconds(timestamp: string): number {
  const parts = timestamp.trim().split(":").map(Number)
  if (parts.some((n) => Number.isNaN(n))) return 0
  if (parts.length === 3) {
    return (parts[0] ?? 0) * 3600 + (parts[1] ?? 0) * 60 + (parts[2] ?? 0)
  }
  if (parts.length === 2) {
    return (parts[0] ?? 0) * 60 + (parts[1] ?? 0)
  }
  return parts[0] ?? 0
}

export function findActiveSegmentId(
  segments: TranscriptSegment[],
  currentTimeSeconds: number,
): string | null {
  for (const segment of segments) {
    const start = parseTimestampToSeconds(segment.startTime)
    const end = parseTimestampToSeconds(segment.endTime)
    if (currentTimeSeconds >= start && currentTimeSeconds <= end) {
      return segment.id
    }
  }
  return null
}

export function computeVirtualWindow(
  totalCount: number,
  scrollTop: number,
  viewportHeight: number,
  rowHeight = VIRTUAL_ROW_HEIGHT,
  overscan = VIRTUAL_OVERSCAN,
): VirtualWindow {
  if (totalCount <= VIRTUALIZATION_THRESHOLD) {
    return {
      isVirtualized: false,
      startIndex: 0,
      endIndex: totalCount,
      paddingTop: 0,
      paddingBottom: 0,
    }
  }

  const visibleCount = Math.max(1, Math.ceil(viewportHeight / rowHeight))
  const rawStart = Math.floor(scrollTop / rowHeight)
  const startIndex = Math.max(0, rawStart - overscan)
  const endIndex = Math.min(totalCount, rawStart + visibleCount + overscan)

  return {
    isVirtualized: true,
    startIndex,
    endIndex,
    paddingTop: startIndex * rowHeight,
    paddingBottom: Math.max(0, (totalCount - endIndex) * rowHeight),
  }
}

export function getUniqueSpeakers(segments: TranscriptSegment[]): string[] {
  const seen = new Set<string>()
  const result: string[] = []
  for (const seg of segments) {
    if (!seen.has(seg.speaker)) {
      seen.add(seg.speaker)
      result.push(seg.speaker)
    }
  }
  return result
}

export function formatSrtTimestamp(timestamp: string): string {
  const normalized = timestamp.trim()
  if (/^\d{2}:\d{2}:\d{2}$/.test(normalized)) {
    return `${normalized},000`
  }
  const totalSec = Math.max(0, Math.floor(parseTimestampToSeconds(normalized)))
  const hours = Math.floor(totalSec / 3600)
  const minutes = Math.floor((totalSec % 3600) / 60)
  const seconds = totalSec % 60
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")},000`
}

export function exportTranscriptToTxt(transcript: TranscriptItem): string {
  const header = [
    transcript.title,
    `Idioma: ${transcript.language} | Falantes: ${transcript.speakersCount}`,
    "",
  ]
  const lines = transcript.segments.map(
    (seg) => `[${seg.startTime} - ${seg.endTime}] ${seg.speaker}: ${seg.text}`,
  )
  return [...header, ...lines].join("\n")
}

export function exportTranscriptToSrt(transcript: TranscriptItem): string {
  return transcript.segments
    .map((seg, index) => {
      const start = formatSrtTimestamp(seg.startTime)
      const end = formatSrtTimestamp(seg.endTime)
      return `${index + 1}\n${start} --> ${end}\n${seg.speaker}: ${seg.text}`
    })
    .join("\n\n")
}

export function exportTranscriptToVtt(transcript: TranscriptItem): string {
  const cues = transcript.segments.map((seg, index) => {
    const start = formatSrtTimestamp(seg.startTime).replace(",", ".")
    const end = formatSrtTimestamp(seg.endTime).replace(",", ".")
    return `${index + 1}\n${start} --> ${end}\n${seg.speaker}: ${seg.text}`
  })
  return ["WEBVTT", ...cues].join("\n\n")
}

export function exportTranscriptToDocxContent(
  transcript: TranscriptItem,
): string {
  const escapeHtml = (value: string) =>
    value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")

  const bodyRows = transcript.segments
    .map(
      (seg) =>
        `<p><strong>${escapeHtml(seg.speaker)}</strong> (${escapeHtml(seg.startTime)} - ${escapeHtml(seg.endTime)}): ${escapeHtml(seg.text)}</p>`,
    )
    .join("\n")

  return `<!DOCTYPE html>
<html lang="pt-BR">
<head><meta charset="utf-8" /><title>${escapeHtml(transcript.title)}</title></head>
<body>
<h1>${escapeHtml(transcript.title)}</h1>
<p>Idioma: ${escapeHtml(transcript.language)} · Falantes: ${transcript.speakersCount}</p>
${bodyRows}
</body>
</html>`
}

export interface ExportArtifact {
  fileName: string
  mimeType: string
  content: string
}

export function buildTranscriptExport(
  transcript: TranscriptItem,
  format: TranscriptExportFormat,
): ExportArtifact {
  const safeSlug = transcript.title
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")

  if (format === "srt") {
    return {
      fileName: `${safeSlug || "transcricao"}.srt`,
      mimeType: "application/x-subrip;charset=utf-8",
      content: exportTranscriptToSrt(transcript),
    }
  }
  if (format === "vtt") {
    return {
      fileName: `${safeSlug || "transcricao"}.vtt`,
      mimeType: "text/vtt;charset=utf-8",
      content: exportTranscriptToVtt(transcript),
    }
  }
  if (format === "docx") {
    return {
      fileName: `${safeSlug || "transcricao"}.docx`,
      mimeType:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      content: exportTranscriptToDocxContent(transcript),
    }
  }
  return {
    fileName: `${safeSlug || "transcricao"}.txt`,
    mimeType: "text/plain;charset=utf-8",
    content: exportTranscriptToTxt(transcript),
  }
}
