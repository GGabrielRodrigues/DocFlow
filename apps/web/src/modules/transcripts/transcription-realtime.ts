import { useEffect, useRef } from "react"
import { docflowApi } from "@/lib/mock-api"
import type { TranscriptionJob } from "@/lib/types"

export interface UseTranscriptionRealtimeOptions {
  jobs: TranscriptionJob[]
  institutionId: string
  pollIntervalMs?: number
  onRefresh: () => void
  onCompleted?: (completedTitles: string[]) => void
}

export interface UseTranscriptionRealtimeResult {
  hasActiveJobs: boolean
  activeCount: number
}

/**
 * Monitora jobs de transcrição em andamento via polling/SSE (RF-09, RF-10).
 */
export function useTranscriptionRealtime({
  jobs,
  institutionId,
  pollIntervalMs = 2500,
  onRefresh,
  onCompleted,
}: UseTranscriptionRealtimeOptions): UseTranscriptionRealtimeResult {
  const onRefreshRef = useRef(onRefresh)
  const onCompletedRef = useRef(onCompleted)
  onRefreshRef.current = onRefresh
  onCompletedRef.current = onCompleted

  const activeCount = jobs.filter(
    (job) => job.status === "Na fila" || job.status === "Em processamento",
  ).length
  const hasActiveJobs = activeCount > 0

  useEffect(() => {
    if (!hasActiveJobs || pollIntervalMs <= 0) return

    const timer = window.setInterval(() => {
      const completedTitles = docflowApi.advanceTranscriptionJobs(institutionId)
      onRefreshRef.current()
      if (completedTitles.length > 0) {
        onCompletedRef.current?.(completedTitles)
      }
    }, pollIntervalMs)

    return () => window.clearInterval(timer)
  }, [hasActiveJobs, institutionId, pollIntervalMs])

  return { hasActiveJobs, activeCount }
}
