import { useEffect, useRef } from "react"
import { docflowApi } from "@/lib/mock-api"
import type { CompressionJob, CompressionProfile } from "@/lib/types"

export interface CompressionProfileConfig {
  id: CompressionProfile
  label: string
  description: string
  estimatedRatio: number
  outputFormat: string
}

export const COMPRESSION_PROFILES: CompressionProfileConfig[] = [
  {
    id: "LIGHT",
    label: "Reunião – leve",
    description:
      "Redução agressiva para reuniões e compartilhamento rápido (720p · H.264).",
    estimatedRatio: 0.32,
    outputFormat: "MP4 (vídeo)",
  },
  {
    id: "HIGH_QUALITY",
    label: "Alta qualidade",
    description:
      "Preserva nitidez de slides e documentos compartilhados em tela (1080p).",
    estimatedRatio: 0.62,
    outputFormat: "MP4 (vídeo)",
  },
  {
    id: "AUDIO_ONLY",
    label: "Somente áudio",
    description:
      "Extrai apenas a faixa de áudio em alta clareza para transcrição e arquivamento leve.",
    estimatedRatio: 0.12,
    outputFormat: "M4A (áudio)",
  },
]

export interface CompressionSavings {
  savedBytes: number
  reductionPercent: number
}

export function calculateCompressionSavings(
  originalSizeBytes: number,
  compressedSizeBytes: number,
): CompressionSavings {
  if (originalSizeBytes <= 0) {
    return { savedBytes: 0, reductionPercent: 0 }
  }
  const savedBytes = Math.max(0, originalSizeBytes - compressedSizeBytes)
  const reductionPercent = Math.round((savedBytes / originalSizeBytes) * 100)
  return { savedBytes, reductionPercent }
}

export interface UseCompressionRealtimeOptions {
  jobs: CompressionJob[]
  institutionId: string
  pollIntervalMs?: number
  onRefresh: () => void
  onCompleted?: (completedTitles: string[]) => void
  /**
   * Avança/consulta os jobs e devolve os títulos concluídos. Sem ela, usa o
   * `mock-api`; com a API (FE-23), consulta `GET /jobs/{id}` e só atualiza a
   * biblioteca quando uma compressão termina (a nova mídia aparece nela).
   */
  advance?: () => string[] | Promise<string[]>
}

export interface UseCompressionRealtimeResult {
  hasActiveJobs: boolean
  activeCount: number
}

/**
 * Monitora jobs de compressão de vídeo em fila/execução (RF-08, RF-09, RNF-01).
 */
export function useCompressionRealtime({
  jobs,
  institutionId,
  pollIntervalMs = 2500,
  onRefresh,
  onCompleted,
  advance,
}: UseCompressionRealtimeOptions): UseCompressionRealtimeResult {
  const onRefreshRef = useRef(onRefresh)
  const onCompletedRef = useRef(onCompleted)
  const advanceRef = useRef(advance)
  const pollingRef = useRef(false)
  onRefreshRef.current = onRefresh
  onCompletedRef.current = onCompleted
  advanceRef.current = advance

  const activeCount = jobs.filter(
    (job) => job.status === "Na fila" || job.status === "Em processamento",
  ).length
  const hasActiveJobs = activeCount > 0

  useEffect(() => {
    if (!hasActiveJobs || pollIntervalMs <= 0) return

    const timer = window.setInterval(() => {
      const customAdvance = advanceRef.current
      if (!customAdvance) {
        const completedTitles = docflowApi.advanceCompressionJobs(institutionId)
        onRefreshRef.current()
        if (completedTitles.length > 0) {
          onCompletedRef.current?.(completedTitles)
        }
        return
      }
      if (pollingRef.current) return
      pollingRef.current = true
      void Promise.resolve()
        .then(customAdvance)
        .then((completedTitles) => {
          if (completedTitles.length === 0) return
          onRefreshRef.current()
          onCompletedRef.current?.(completedTitles)
        })
        .catch(() => undefined)
        .finally(() => {
          pollingRef.current = false
        })
    }, pollIntervalMs)

    return () => window.clearInterval(timer)
  }, [hasActiveJobs, institutionId, pollIntervalMs])

  return { hasActiveJobs, activeCount }
}
