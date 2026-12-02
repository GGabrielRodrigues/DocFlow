import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { docflowTypedApi } from "@/lib/api-client"
import type { JobResponse, SegmentEditRequest } from "@/lib/api-schema.gen"
import { ApiProblemError } from "@/lib/http-client"
import { useMutation, useQuery, useQueryClient } from "@/lib/query"
import type {
  MediaItem,
  Page,
  TranscriptEditEntry,
  TranscriptItem,
  User,
} from "@/lib/types"
import { resolveApiMediaUrl } from "@/modules/media/media-api"
import { TranscriptsPage } from "./TranscriptsPage"
import type { TranscriptExportFormat } from "./transcript-utils"
import {
  type ApiTranscriptDetail,
  type TranscriptionRequestOptions,
  clearTranscriptsNavigationIntent,
  downloadApiTranscriptExport,
  fetchApiTranscriptEdits,
  fetchApiTranscriptSegments,
  fetchApiTranscriptionJobs,
  fetchApiTranscripts,
  mapApiSegment,
  mapApiTranscriptionJob,
  readTranscriptsNavigationIntent,
  requestApiTranscription,
  resolveSpeakerId,
  transcriptQueryKeys,
} from "./transcripts-api"

const EMPTY_TRANSCRIPTS: TranscriptItem[] = []
const EMPTY_JOBS: JobResponse[] = []
const EMPTY_EDITS: TranscriptEditEntry[] = []

function isActiveJob(job: JobResponse): boolean {
  return job.state === "QUEUED" || job.state === "PROCESSING"
}

function upsertJob(jobs: JobResponse[], job: JobResponse): JobResponse[] {
  const exists = jobs.some((item) => item.id === job.id)
  return exists
    ? jobs.map((item) => (item.id === job.id ? job : item))
    : [job, ...jobs]
}

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : "Não foi possível concluir a operação."
}

export interface ApiTranscriptsPageProps {
  media: MediaItem[]
  users: User[]
  currentUser: User
  pollIntervalMs?: number
  onNavigate: (page: Page) => void
  onNotify: (message: string) => void
  /** Recarrega a biblioteca de mídias (ex.: `latest_transcript_id` após concluir). */
  onMediaChanged?: () => void
}

/**
 * Tela de transcrições integrada à API (FE-19): solicitação com idioma e nº de
 * falantes, acompanhamento do job por polling de `GET /jobs/{id}` (o `EventSource`
 * não envia `Authorization`), editor com trechos paginados, histórico e exportação.
 */
export function ApiTranscriptsPage({
  media,
  users,
  currentUser,
  pollIntervalMs = 2500,
  onNavigate,
  onNotify,
  onMediaChanged,
}: ApiTranscriptsPageProps) {
  const queryClient = useQueryClient()
  const userId = currentUser.id
  const [intent] = useState(readTranscriptsNavigationIntent)
  const [openTranscriptId, setOpenTranscriptId] = useState<string | null>(
    intent?.openTranscriptId ?? null,
  )
  const [loadingMoreSegments, setLoadingMoreSegments] = useState(false)

  useEffect(() => {
    clearTranscriptsNavigationIntent()
  }, [])

  const listKey = useMemo(() => transcriptQueryKeys.list(userId), [userId])
  const jobsKey = useMemo(() => transcriptQueryKeys.jobs(userId), [userId])
  const detailKey = useMemo(
    () => transcriptQueryKeys.detail(userId, openTranscriptId ?? ""),
    [userId, openTranscriptId],
  )
  const editsKey = useMemo(
    () => transcriptQueryKeys.edits(userId, openTranscriptId ?? ""),
    [userId, openTranscriptId],
  )

  const transcriptsQuery = useQuery<TranscriptItem[]>({
    queryKey: listKey,
    queryFn: () => fetchApiTranscripts(currentUser.institutionId),
    initialData: EMPTY_TRANSCRIPTS,
  })
  const transcripts = transcriptsQuery.data

  const jobsQuery = useQuery<JobResponse[]>({
    queryKey: jobsKey,
    queryFn: fetchApiTranscriptionJobs,
    initialData: EMPTY_JOBS,
  })
  const apiJobs = jobsQuery.data

  const baseFor = useCallback(
    (transcriptId: string) => {
      const summary = transcripts.find((item) => item.id === transcriptId)
      const mediaItem = media.find(
        (item) => item.latestTranscriptId === transcriptId,
      )
      return {
        institutionId: currentUser.institutionId,
        title: summary?.title ?? mediaItem?.title ?? "Transcrição",
        updatedAt: summary?.updatedAt ?? new Date().toISOString(),
      }
    },
    [currentUser.institutionId, media, transcripts],
  )

  const detailQuery = useQuery<ApiTranscriptDetail | undefined>({
    queryKey: detailKey,
    queryFn: () =>
      openTranscriptId
        ? fetchApiTranscriptSegments(
            openTranscriptId,
            1,
            baseFor(openTranscriptId),
          )
        : undefined,
    enabled: Boolean(openTranscriptId),
  })
  const detail =
    openTranscriptId && detailQuery.data?.transcript.id === openTranscriptId
      ? detailQuery.data
      : undefined

  const editsQuery = useQuery<TranscriptEditEntry[]>({
    queryKey: editsKey,
    queryFn: () =>
      openTranscriptId
        ? fetchApiTranscriptEdits(openTranscriptId)
        : EMPTY_EDITS,
    initialData: EMPTY_EDITS,
    enabled: Boolean(openTranscriptId),
  })

  const setDetail = (
    update: (current: ApiTranscriptDetail) => ApiTranscriptDetail,
  ) => {
    const current = queryClient.getQueryData<ApiTranscriptDetail>(detailKey)
    if (current) queryClient.setQueryData(detailKey, update(current))
  }

  const refreshAfterEdit = () => {
    queryClient.invalidateQueries({ queryKey: editsKey })
    queryClient.invalidateQueries({ queryKey: listKey })
  }

  const setJob = (job: JobResponse) => {
    const current = queryClient.getQueryData<JobResponse[]>(jobsKey) ?? []
    queryClient.setQueryData(jobsKey, upsertJob(current, job))
  }

  const notifyLocalError = (error: unknown) => {
    // Erros da API (RFC 9457) já são exibidos pelo aviso global do http-client.
    if (!(error instanceof ApiProblemError)) onNotify(errorMessage(error))
  }

  const mediaTitle = (mediaId: string) =>
    media.find((item) => item.id === mediaId)?.title ?? "Mídia"

  // ---------------------------------------------------------------------------
  // Acompanhamento dos jobs por polling
  // ---------------------------------------------------------------------------
  const activeJobIds = apiJobs
    .filter(isActiveJob)
    .map((job) => job.id)
    .join(",")
  const pollingRef = useRef(false)
  const onNotifyRef = useRef(onNotify)
  const onMediaChangedRef = useRef(onMediaChanged)
  const mediaRef = useRef(media)
  onNotifyRef.current = onNotify
  onMediaChangedRef.current = onMediaChanged
  mediaRef.current = media

  useEffect(() => {
    if (!activeJobIds || pollIntervalMs <= 0) return
    const ids = activeJobIds.split(",")
    const timer = window.setInterval(() => {
      if (pollingRef.current) return
      pollingRef.current = true
      void Promise.all(
        ids.map((id) => docflowTypedApi.jobs.getJob(id).catch(() => null)),
      )
        .then((results) => {
          const fresh = results.filter(
            (job): job is JobResponse => job !== null,
          )
          if (!fresh.length) return
          let current = queryClient.getQueryData<JobResponse[]>(jobsKey) ?? []
          for (const job of fresh) current = upsertJob(current, job)
          queryClient.setQueryData(jobsKey, current)

          const completed = fresh.filter((job) => job.state === "COMPLETED")
          if (!completed.length) return
          queryClient.invalidateQueries({ queryKey: listKey })
          onMediaChangedRef.current?.()
          const titles = completed.map(
            (job) =>
              mediaRef.current.find((item) => item.id === job.resource_id)
                ?.title ?? "Mídia",
          )
          onNotifyRef.current(
            titles.length === 1
              ? `Transcrição concluída: "${titles[0]}".`
              : `${titles.length} transcrições concluídas com sucesso.`,
          )
        })
        .finally(() => {
          pollingRef.current = false
        })
    }, pollIntervalMs)
    return () => window.clearInterval(timer)
  }, [activeJobIds, jobsKey, listKey, pollIntervalMs, queryClient])

  // ---------------------------------------------------------------------------
  // Mutações
  // ---------------------------------------------------------------------------
  const requestMutation = useMutation({
    mutationFn: ({
      mediaId,
      options,
    }: {
      mediaId: string
      options: TranscriptionRequestOptions
    }) => requestApiTranscription(mediaId, options),
    onSuccess: (job, { options }) => {
      setJob(job)
      if (job.state === "COMPLETED") {
        onNotify(
          `"${mediaTitle(job.resource_id)}" já tem uma transcrição concluída com esses parâmetros.`,
        )
        return
      }
      onNotify(
        `Transcrição solicitada e adicionada à fila (${options.language}).`,
      )
    },
  })

  const cancelMutation = useMutation({
    mutationFn: (jobId: string) => docflowTypedApi.jobs.cancelJob(jobId),
    onSuccess: (job) => {
      setJob(job)
      onNotify("Transcrição cancelada.")
    },
  })

  const retryMutation = useMutation({
    mutationFn: (jobId: string) => docflowTypedApi.jobs.reprocessJob(jobId),
    onSuccess: (job) => {
      setJob(job)
      onNotify("Reprocessamento da transcrição iniciado.")
    },
  })

  const updateSegmentMutation = useMutation({
    mutationFn: async ({
      transcriptId,
      segmentId,
      text,
      speaker,
    }: {
      transcriptId: string
      segmentId: string
      text: string
      speaker: string
    }) => {
      if (!detail) throw new Error("Transcrição ainda não carregada.")
      const segment = detail.transcript.segments.find(
        (item) => item.id === segmentId,
      )
      if (!segment) throw new Error("Trecho não encontrado.")
      const body: SegmentEditRequest = {}
      const trimmed = text.trim()
      if (!trimmed) throw new Error("O texto do trecho não pode ficar vazio.")
      if (trimmed !== segment.text) body.text = trimmed
      if (speaker !== segment.speaker) {
        const speakerId = resolveSpeakerId(detail.transcript, speaker)
        if (speakerId === undefined) throw new Error("Falante não encontrado.")
        body.speaker_id = speakerId
      }
      if (!Object.keys(body).length) return null
      return docflowTypedApi.transcripts.updateSegment(
        transcriptId,
        segmentId,
        body,
      )
    },
    onSuccess: (updated) => {
      if (!updated) return
      const mapped = mapApiSegment(updated)
      setDetail((current) => ({
        ...current,
        transcript: {
          ...current.transcript,
          segments: current.transcript.segments.map((item) =>
            item.id === mapped.id ? mapped : item,
          ),
        },
      }))
      refreshAfterEdit()
      onNotify("Trecho da transcrição atualizado.")
    },
  })

  const renameSpeakerMutation = useMutation({
    mutationFn: ({
      transcriptId,
      oldSpeaker,
      newSpeaker,
    }: {
      transcriptId: string
      oldSpeaker: string
      newSpeaker: string
    }) => {
      if (!detail) throw new Error("Transcrição ainda não carregada.")
      const speakerId = resolveSpeakerId(detail.transcript, oldSpeaker)
      if (!speakerId) throw new Error("Falante não encontrado.")
      const name = newSpeaker.trim()
      if (
        name !== oldSpeaker &&
        detail.transcript.speakers?.some((speaker) => speaker.name === name)
      ) {
        throw new Error(
          `Já existe um falante chamado "${name}". Use "Mesclar" para unir os dois.`,
        )
      }
      return docflowTypedApi.transcripts.renameSpeaker(
        transcriptId,
        speakerId,
        { name },
      )
    },
    onSuccess: (speaker) => {
      setDetail((current) => ({
        ...current,
        transcript: {
          ...current.transcript,
          speakers: current.transcript.speakers?.map((item) =>
            item.id === speaker.id ? { ...item, name: speaker.name } : item,
          ),
          segments: current.transcript.segments.map((item) =>
            item.speakerId === speaker.id
              ? { ...item, speaker: speaker.name }
              : item,
          ),
        },
      }))
      refreshAfterEdit()
      onNotify("Falante renomeado em todos os trechos da transcrição.")
    },
  })

  const mergeSpeakersMutation = useMutation({
    mutationFn: async ({
      transcriptId,
      sourceSpeaker,
      targetSpeaker,
    }: {
      transcriptId: string
      sourceSpeaker: string
      targetSpeaker: string
    }) => {
      if (!detail) throw new Error("Transcrição ainda não carregada.")
      const sourceId = resolveSpeakerId(detail.transcript, sourceSpeaker)
      const targetId = resolveSpeakerId(detail.transcript, targetSpeaker)
      if (!sourceId || !targetId) throw new Error("Falante não encontrado.")
      const target = await docflowTypedApi.transcripts.mergeSpeakers(
        transcriptId,
        sourceId,
        { target_speaker_id: targetId },
      )
      return { sourceId, target }
    },
    onSuccess: ({ sourceId, target }) => {
      setDetail((current) => {
        const speakers = current.transcript.speakers?.filter(
          (item) => item.id !== sourceId,
        )
        return {
          ...current,
          transcript: {
            ...current.transcript,
            speakers,
            speakersCount: speakers?.length ?? 0,
            segments: current.transcript.segments.map((item) =>
              item.speakerId === sourceId
                ? { ...item, speakerId: target.id, speaker: target.name }
                : item,
            ),
          },
        }
      })
      refreshAfterEdit()
      onNotify(`Falantes mesclados em "${target.name}".`)
    },
  })

  // ---------------------------------------------------------------------------
  // Editor
  // ---------------------------------------------------------------------------
  const loadMoreSegments = () => {
    if (!detail || loadingMoreSegments) return
    setLoadingMoreSegments(true)
    fetchApiTranscriptSegments(
      detail.transcript.id,
      detail.page + 1,
      detail.transcript,
      detail.transcript.segments,
    )
      .then((next) => queryClient.setQueryData(detailKey, next))
      .catch(notifyLocalError)
      .finally(() => setLoadingMoreSegments(false))
  }

  const exportFile = (format: TranscriptExportFormat) => {
    if (!detail) return
    downloadApiTranscriptExport(detail.transcript, format)
      .then((fileName) => onNotify(`Transcrição exportada: "${fileName}".`))
      .catch(notifyLocalError)
  }

  const openMediaId = detail?.transcript.mediaId
  const resolveMediaUrl = useCallback(
    () =>
      openMediaId
        ? resolveApiMediaUrl(openMediaId, "preview")
        : Promise.reject(new Error("Mídia não encontrada.")),
    [openMediaId],
  )

  const resolveEditorName = (editorId: string) =>
    editorId === currentUser.id
      ? currentUser.name
      : (users.find((user) => user.id === editorId)?.name ?? "Usuário")

  const jobs = useMemo(
    () => apiJobs.map((job) => mapApiTranscriptionJob(job, media, transcripts)),
    [apiJobs, media, transcripts],
  )

  return (
    <TranscriptsPage
      apiMode
      transcripts={transcripts}
      jobs={jobs}
      media={media}
      users={users}
      currentUser={currentUser}
      // O polling da API é feito acima; desliga a simulação do `mock-api`.
      pollIntervalMs={0}
      initialRequestMediaId={intent?.requestMediaId}
      openTranscriptId={openTranscriptId}
      onOpenTranscript={setOpenTranscriptId}
      editorTranscript={detail?.transcript}
      editorLoading={detailQuery.isLoading}
      editorExtras={{
        onExportFile: exportFile,
        resolveMediaUrl,
        hasMoreSegments: detail ? detail.page < detail.totalPages : false,
        loadingMoreSegments,
        onLoadMoreSegments: loadMoreSegments,
        onMergeSpeakers: (transcriptId, sourceSpeaker, targetSpeaker) =>
          mergeSpeakersMutation.mutate({
            transcriptId,
            sourceSpeaker,
            targetSpeaker,
          }),
        edits: editsQuery.data,
        resolveEditorName,
      }}
      onNavigate={onNavigate}
      onRequestTranscription={(mediaId, _provider, options) =>
        requestMutation.mutate({ mediaId, options })
      }
      onCancelTranscriptionJob={(jobId) => cancelMutation.mutate(jobId)}
      onRetryTranscriptionJob={(jobId) => retryMutation.mutate(jobId)}
      onUpdateSegment={(transcriptId, segmentId, text, speaker) =>
        updateSegmentMutation.mutate({ transcriptId, segmentId, text, speaker })
      }
      onRenameSpeaker={(transcriptId, oldSpeaker, newSpeaker) =>
        renameSpeakerMutation.mutate({ transcriptId, oldSpeaker, newSpeaker })
      }
      onRefresh={() => {
        void jobsQuery.refetch().catch(() => undefined)
        void transcriptsQuery.refetch().catch(() => undefined)
      }}
      onNotify={onNotify}
    />
  )
}
