import { useCallback, useMemo, useRef } from "react"
import { docflowTypedApi } from "@/lib/api-client"
import type { JobResponse } from "@/lib/api-schema.gen"
import { useMutation, useQuery, useQueryClient } from "@/lib/query"
import type {
  CompressionJob,
  CompressionJobStatus,
  CompressionProfile,
  MediaItem,
} from "@/lib/types"
import { COMPRESSION_PROFILES } from "./compression-realtime"
import { MEDIA_QUERY_KEY } from "./media-api"

/**
 * Integração da compressão de vídeo com a API real (FE-23), no padrão de
 * `media-api.ts` (FE-18): `POST /media/{id}/compress` e polling de
 * `GET /jobs/{id}` (o `EventSource` do SSE não envia `Authorization`).
 */

/** Sob a chave da mídia: o logout, que invalida a biblioteca, limpa também os jobs. */
export const COMPRESSION_JOBS_QUERY_KEY = [
  ...MEDIA_QUERY_KEY,
  "compression-jobs",
] as const

/** A API aceita no máximo 200 jobs por página (`GET /jobs`). */
const JOBS_PAGE_LIMIT = 200

const EMPTY_JOBS: JobResponse[] = []

const JOB_STATUS_LABELS: Record<JobResponse["state"], CompressionJobStatus> = {
  QUEUED: "Na fila",
  PROCESSING: "Em processamento",
  COMPLETED: "Concluído",
  FAILED: "Falhou",
  CANCELED: "Cancelado",
}

function isActiveJob(job: JobResponse): boolean {
  return job.state === "QUEUED" || job.state === "PROCESSING"
}

function upsertJob(jobs: JobResponse[], job: JobResponse): JobResponse[] {
  return jobs.some((item) => item.id === job.id)
    ? jobs.map((item) => (item.id === job.id ? job : item))
    : [job, ...jobs]
}

function titleFromFileName(fileName: string): string {
  return fileName.replace(/\.[^/.]+$/, "") || fileName
}

function newIdempotencyKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export function compressionProfileLabel(profile: CompressionProfile): string {
  return (
    COMPRESSION_PROFILES.find((item) => item.id === profile)?.label ?? profile
  )
}

/** Converte o `Job` da API (`type = VIDEO_COMPRESSION`) para o modelo da tela. */
export function mapApiCompressionJob(
  job: JobResponse,
  media: MediaItem[],
): CompressionJob {
  const source = media.find((item) => item.id === job.resource_id)
  const details = job.compression ?? null
  const profile: CompressionProfile = details?.profile ?? "LIGHT"
  const sourceFileName = source?.fileName ?? "Mídia original"
  return {
    id: job.id,
    institutionId: job.institution_id,
    sourceMediaId: job.resource_id,
    sourceTitle: source?.title ?? titleFromFileName(sourceFileName),
    sourceFileName,
    profile,
    profileLabel: compressionProfileLabel(profile),
    originalSizeBytes: details?.original_size_bytes ?? source?.sizeBytes ?? 0,
    compressedSizeBytes: details?.output_size_bytes ?? undefined,
    outputMediaId: details?.output_media_id ?? undefined,
    outputFileName: details?.output_filename ?? undefined,
    status: JOB_STATUS_LABELS[job.state],
    progressPercent: job.progress_percent,
    // O job não expõe o solicitante; a nova mídia traz o autor.
    requestedBy: "",
    createdAt: job.created_at,
    updatedAt: job.updated_at,
    errorMessage: job.error ?? undefined,
  }
}

export async function fetchApiCompressionJobs(): Promise<JobResponse[]> {
  const response = await docflowTypedApi.jobs.listJobs({
    job_type: "VIDEO_COMPRESSION",
    limit: JOBS_PAGE_LIMIT,
  })
  return response.items
}

export function requestApiCompression(
  mediaId: string,
  profile: CompressionProfile,
  idempotencyKey: string = newIdempotencyKey(),
): Promise<JobResponse> {
  return docflowTypedApi.media.requestCompression(
    mediaId,
    { profile },
    idempotencyKey,
  )
}

export interface UseApiCompressionJobsOptions {
  enabled: boolean
  media: MediaItem[]
  onNotify: (message: string) => void
}

export interface UseApiCompressionJobsResult {
  jobs: CompressionJob[]
  /**
   * Consulta os jobs ativos (`GET /jobs/{id}`), atualiza o cache e devolve os
   * títulos dos que concluíram nesta rodada (usado por `useCompressionRealtime`).
   */
  advance: () => Promise<string[]>
  request: (mediaId: string, profile: CompressionProfile) => void
  cancel: (jobId: string) => void
  retry: (jobId: string) => void
}

export function useApiCompressionJobs({
  enabled,
  media,
  onNotify,
}: UseApiCompressionJobsOptions): UseApiCompressionJobsResult {
  const queryClient = useQueryClient()
  const mediaRef = useRef(media)
  const onNotifyRef = useRef(onNotify)
  mediaRef.current = media
  onNotifyRef.current = onNotify

  const jobsQuery = useQuery<JobResponse[]>({
    queryKey: COMPRESSION_JOBS_QUERY_KEY,
    queryFn: fetchApiCompressionJobs,
    initialData: EMPTY_JOBS,
    enabled,
  })
  const apiJobs = enabled ? jobsQuery.data : EMPTY_JOBS
  const jobs = useMemo(
    () => apiJobs.map((job) => mapApiCompressionJob(job, media)),
    [apiJobs, media],
  )

  const setJob = useCallback(
    (job: JobResponse) => {
      const current =
        queryClient.getQueryData<JobResponse[]>(COMPRESSION_JOBS_QUERY_KEY) ??
        EMPTY_JOBS
      queryClient.setQueryData(
        COMPRESSION_JOBS_QUERY_KEY,
        upsertJob(current, job),
      )
    },
    [queryClient],
  )

  const advance = useCallback(async (): Promise<string[]> => {
    const active = (
      queryClient.getQueryData<JobResponse[]>(COMPRESSION_JOBS_QUERY_KEY) ??
      EMPTY_JOBS
    ).filter(isActiveJob)
    if (!active.length) return []
    const results = await Promise.all(
      active.map((job) =>
        docflowTypedApi.jobs.getJob(job.id).catch(() => null),
      ),
    )
    const fresh = results.filter((job): job is JobResponse => job !== null)
    let current =
      queryClient.getQueryData<JobResponse[]>(COMPRESSION_JOBS_QUERY_KEY) ??
      EMPTY_JOBS
    for (const job of fresh) current = upsertJob(current, job)
    queryClient.setQueryData(COMPRESSION_JOBS_QUERY_KEY, current)
    return fresh
      .filter((job) => job.state === "COMPLETED")
      .map((job) => {
        const mapped = mapApiCompressionJob(job, mediaRef.current)
        return `${mapped.sourceTitle} (${mapped.profileLabel})`
      })
  }, [queryClient])

  const requestMutation = useMutation({
    mutationFn: ({
      mediaId,
      profile,
    }: {
      mediaId: string
      profile: CompressionProfile
    }) => requestApiCompression(mediaId, profile),
    onSuccess: (job) => {
      setJob(job)
      onNotifyRef.current(
        job.state === "COMPLETED"
          ? "Esta mídia já tem uma versão comprimida com esse perfil."
          : "Compressão adicionada à fila. O arquivo original será preservado.",
      )
    },
  })

  const cancelMutation = useMutation({
    mutationFn: (jobId: string) => docflowTypedApi.jobs.cancelJob(jobId),
    onSuccess: (job) => {
      setJob(job)
      onNotifyRef.current("Compressão cancelada.")
    },
  })

  const retryMutation = useMutation({
    mutationFn: (jobId: string) => docflowTypedApi.jobs.reprocessJob(jobId),
    onSuccess: (job) => {
      setJob(job)
      onNotifyRef.current("Reprocessamento da compressão iniciado.")
    },
  })

  const requestCompression = requestMutation.mutate
  const request = useCallback(
    (mediaId: string, profile: CompressionProfile) =>
      requestCompression({ mediaId, profile }),
    [requestCompression],
  )

  return {
    jobs,
    advance,
    request,
    cancel: cancelMutation.mutate,
    retry: retryMutation.mutate,
  }
}
