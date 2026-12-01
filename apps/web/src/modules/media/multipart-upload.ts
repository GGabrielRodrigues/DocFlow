import { docflowTypedApi } from "@/lib/api-client"
import { formatFileSize } from "@/lib/formatters"

export const MAX_MEDIA_SIZE_BYTES = 10 * 1024 * 1024 * 1024 // 10 GiB (RF-05, RN-05)
export const MAX_MEDIA_DURATION_SECONDS = 9000 // 2h30 = 150 minutos (RN-05)
export const DEFAULT_PART_SIZE_BYTES = 50 * 1024 * 1024 // 50 MiB (Cloudflare Tunnel < 100 MB)
export const DEFAULT_MAX_CONCURRENCY = 3
export const DEFAULT_RETRY_DELAYS_MS = [1000, 3000, 9000]

export const ALLOWED_MEDIA_EXTENSIONS = [
  "mp4",
  "mkv",
  "mov",
  "webm",
  "mp3",
  "wav",
  "m4a",
  "flac",
  "ogg",
] as const

export const ALLOWED_MEDIA_MIME_TYPES = new Set([
  "video/mp4",
  "video/x-matroska",
  "video/quicktime",
  "video/webm",
  "audio/mpeg",
  "audio/mp3",
  "audio/wav",
  "audio/x-wav",
  "audio/mp4",
  "audio/x-m4a",
  "audio/flac",
  "audio/ogg",
])

export type MultipartUploadStatus = "idle" | "uploading" | "paused" | "completed" | "canceled" | "error"

export interface MediaValidationResult {
  valid: boolean
  error?: string
}

export interface MultipartInitInput {
  filename: string
  contentType: string
  sizeBytes: number
  durationSeconds: number
}

export interface MultipartInitResponse {
  mediaId: string
  uploadId: string
  partSize: number
  totalParts: number
}

export interface PresignedPart {
  partNumber: number
  url: string
}

export interface CompletedPart {
  partNumber: number
  etag: string
}

export interface UploadPartInput {
  mediaId: string
  uploadId: string
  partNumber: number
  url: string
  blob: Blob
  byteLength: number
  signal: AbortSignal
  onProgress: (loadedBytes: number) => void
}

export interface UploadPartResult {
  etag: string
}

export interface MultipartUploadTransport {
  initUpload: (input: MultipartInitInput) => Promise<MultipartInitResponse>
  presignParts: (
    mediaId: string,
    partNumbers: number[],
  ) => Promise<PresignedPart[]>
  uploadPart: (input: UploadPartInput) => Promise<UploadPartResult>
  completeUpload: (mediaId: string, parts: CompletedPart[]) => Promise<void>
  abortUpload: (mediaId: string) => Promise<void>
}

export interface MultipartUploadSnapshot {
  status: MultipartUploadStatus
  mediaId: string | null
  uploadId: string | null
  totalBytes: number
  uploadedBytes: number
  progressPercent: number
  totalParts: number
  completedPartsCount: number
  activePartsCount: number
  speedBytesPerSecond: number
  etaSeconds: number | null
  errorMessage: string | null
}

export interface MultipartUploadOptions {
  file: File
  durationSeconds?: number
  transport?: MultipartUploadTransport
  partSizeBytes?: number
  maxConcurrency?: number
  retryDelaysMs?: number[]
  onProgress?: (snapshot: MultipartUploadSnapshot) => void
}

export interface MultipartUploadResult {
  mediaId: string
  uploadId: string
  totalParts: number
  completedParts: CompletedPart[]
}

interface PartByteRange {
  start: number
  end: number
  byteLength: number
}

interface FailureHolder {
  error: Error | null
}

export function getFileExtension(fileName: string): string {
  const parts = fileName.toLowerCase().split(".")
  return parts.length > 1 ? parts[parts.length - 1] || "" : ""
}

export function calculateTotalParts(
  sizeBytes: number,
  partSizeBytes = DEFAULT_PART_SIZE_BYTES,
): number {
  if (sizeBytes <= 0) return 1
  return Math.max(1, Math.ceil(sizeBytes / partSizeBytes))
}

export function validateMediaFile(
  file: File,
  durationSeconds?: number | null,
): MediaValidationResult {
  if (file.size <= 0) {
    return {
      valid: false,
      error: `O arquivo "${file.name}" está vazio e não pode ser enviado.`,
    }
  }

  if (file.size > MAX_MEDIA_SIZE_BYTES) {
    return {
      valid: false,
      error: `O arquivo "${file.name}" (${formatFileSize(file.size)}) excede o limite máximo de 10 GB.`,
    }
  }

  const ext = getFileExtension(file.name)
  const hasAllowedExtension =
    (ALLOWED_MEDIA_EXTENSIONS as readonly string[]).includes(ext)
  const hasAllowedMime = file.type
    ? ALLOWED_MEDIA_MIME_TYPES.has(file.type.toLowerCase())
    : false

  if (!hasAllowedExtension && !hasAllowedMime) {
    return {
      valid: false,
      error: `Formato não suportado para "${file.name}". Use vídeo (MP4, MKV, MOV, WEBM) ou áudio (MP3, WAV, M4A, FLAC, OGG).`,
    }
  }

  if (
    typeof durationSeconds === "number" &&
    Number.isFinite(durationSeconds) &&
    durationSeconds > MAX_MEDIA_DURATION_SECONDS
  ) {
    return {
      valid: false,
      error:
        "A duração da gravação excede o limite máximo de 2h30 (150 minutos) permitido.",
    }
  }

  return { valid: true }
}

export function formatTransferSpeed(bytesPerSecond: number): string {
  if (!Number.isFinite(bytesPerSecond) || bytesPerSecond <= 0) {
    return "0 KB/s"
  }
  const kb = bytesPerSecond / 1024
  if (kb < 1024) {
    return `${kb.toFixed(0)} KB/s`
  }
  const mb = kb / 1024
  return `${mb.toFixed(1).replace(".", ",")} MB/s`
}

export function formatRemainingTime(seconds: number | null): string {
  if (seconds === null || !Number.isFinite(seconds) || seconds < 0) {
    return "Calculando..."
  }
  const rounded = Math.ceil(seconds)
  if (rounded < 60) {
    return `${rounded} s`
  }
  const minutes = Math.floor(rounded / 60)
  const remainingSec = rounded % 60
  if (minutes < 60) {
    return remainingSec > 0
      ? `${minutes} min ${remainingSec} s`
      : `${minutes} min`
  }
  const hours = Math.floor(minutes / 60)
  const remainingMin = minutes % 60
  return `${hours} h ${String(remainingMin).padStart(2, "0")} min`
}

function sleep(ms: number, signal: AbortSignal): Promise<void> {
  if (ms <= 0) return Promise.resolve()
  return new Promise((resolve, reject) => {
    const timer = window.setTimeout(() => {
      signal.removeEventListener("abort", onAbort)
      resolve()
    }, ms)
    const onAbort = () => {
      window.clearTimeout(timer)
      reject(new DOMException("Upload cancelado", "AbortError"))
    }
    if (signal.aborted) {
      onAbort()
      return
    }
    signal.addEventListener("abort", onAbort, { once: true })
  })
}

/**
 * Lê a duração real do arquivo no navegador (metadados do `<video>`), para declarar no
 * início do upload. Retorna `null` quando o navegador não consegue ler o formato; o
 * worker valida a duração definitiva com ffprobe de qualquer forma.
 */
export function readMediaDurationSeconds(
  file: File,
  timeoutMs = 10_000,
): Promise<number | null> {
  if (typeof URL.createObjectURL !== "function") return Promise.resolve(null)
  return new Promise((resolve) => {
    const element = document.createElement("video")
    const objectUrl = URL.createObjectURL(file)
    let settled = false
    const finish = (value: number | null) => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      element.removeAttribute("src")
      URL.revokeObjectURL(objectUrl)
      resolve(value)
    }
    const timer = window.setTimeout(() => finish(null), timeoutMs)
    element.preload = "metadata"
    element.onloadedmetadata = () =>
      finish(
        Number.isFinite(element.duration) && element.duration > 0
          ? Math.ceil(element.duration)
          : null,
      )
    element.onerror = () => finish(null)
    element.src = objectUrl
  })
}

export function createApiMultipartTransport(): MultipartUploadTransport {
  return {
    async initUpload(
      input: MultipartInitInput,
    ): Promise<MultipartInitResponse> {
      const response = await docflowTypedApi.media.initUpload({
        filename: input.filename,
        content_type: input.contentType,
        size_bytes: input.sizeBytes,
        duration_seconds: input.durationSeconds,
      })
      return {
        mediaId: response.media_id,
        uploadId: response.upload_id,
        partSize: response.part_size || DEFAULT_PART_SIZE_BYTES,
        totalParts: response.total_parts,
      }
    },

    async presignParts(
      mediaId: string,
      partNumbers: number[],
    ): Promise<PresignedPart[]> {
      const response = await docflowTypedApi.media.presignParts(mediaId, {
        part_numbers: partNumbers,
      })
      return response.parts.map((part) => ({
        partNumber: Number(part.part_number ?? part.partNumber),
        url: String(part.url ?? part.presigned_url),
      }))
    },

    async uploadPart(input: UploadPartInput): Promise<UploadPartResult> {
      const response = await fetch(input.url, {
        method: "PUT",
        body: input.blob,
        signal: input.signal,
      })
      if (!response.ok) {
        throw new Error(
          `Falha ao enviar parte ${input.partNumber} (HTTP ${response.status}).`,
        )
      }
      const rawEtag = response.headers.get("ETag")
      if (!rawEtag) {
        // Sem ETag não há como completar o multipart. Normalmente indica CORS do bucket
        // sem `ExposeHeaders: ETag` para a origem do front.
        throw new Error(
          "O armazenamento não retornou o identificador da parte (ETag). Verifique o CORS do bucket.",
        )
      }
      input.onProgress(input.byteLength)
      return { etag: rawEtag.replace(/^"|"$/g, "") }
    },

    async completeUpload(
      mediaId: string,
      parts: CompletedPart[],
    ): Promise<void> {
      await docflowTypedApi.media.completeUpload(mediaId, {
        parts: parts.map((p) => ({
          part_number: p.partNumber,
          etag: p.etag,
        })),
      })
    },

    async abortUpload(mediaId: string): Promise<void> {
      await docflowTypedApi.media.abortUpload(mediaId)
    },
  }
}

export interface SimulatedTransportOptions {
  partDelayMs?: number
  partSizeBytes?: number
}

export function createSimulatedMultipartTransport(
  options: SimulatedTransportOptions = {},
): MultipartUploadTransport {
  const partDelayMs = options.partDelayMs ?? 120
  const partSizeBytes = options.partSizeBytes ?? DEFAULT_PART_SIZE_BYTES

  return {
    async initUpload(
      input: MultipartInitInput,
    ): Promise<MultipartInitResponse> {
      const totalParts = calculateTotalParts(input.sizeBytes, partSizeBytes)
      return {
        mediaId: crypto.randomUUID(),
        uploadId: `upload-${crypto.randomUUID().slice(0, 8)}`,
        partSize: partSizeBytes,
        totalParts,
      }
    },

    async presignParts(
      mediaId: string,
      partNumbers: number[],
    ): Promise<PresignedPart[]> {
      return partNumbers.map((partNumber) => ({
        partNumber,
        url: `https://s3.docflow.local/media-raw/${mediaId}?partNumber=${partNumber}`,
      }))
    },

    async uploadPart(input: UploadPartInput): Promise<UploadPartResult> {
      const halfBytes = Math.floor(input.byteLength / 2)
      await sleep(Math.floor(partDelayMs / 2), input.signal)
      input.onProgress(halfBytes)
      await sleep(Math.ceil(partDelayMs / 2), input.signal)
      input.onProgress(input.byteLength)
      return {
        etag: `etag-${input.mediaId.slice(0, 6)}-p${input.partNumber}`,
      }
    },

    async completeUpload(): Promise<void> {
      return Promise.resolve()
    },

    async abortUpload(): Promise<void> {
      return Promise.resolve()
    },
  }
}

export class MultipartUploadController {
  private readonly file: File
  private readonly durationSeconds: number
  private readonly transport: MultipartUploadTransport
  private readonly partSizeBytes: number
  private readonly maxConcurrency: number
  private readonly retryDelaysMs: number[]
  private readonly onProgress?: (snapshot: MultipartUploadSnapshot) => void

  private status: MultipartUploadStatus = "idle"
  private mediaId: string | null = null
  private uploadId: string | null = null
  private totalParts = 0
  private completedParts = new Map<number, string>()
  private inFlightBytes = new Map<number, number>()
  private activePartsCount = 0
  private errorMessage: string | null = null
  private abortController: AbortController | null = null

  private runStartedAt = 0
  private bytesAtRunStart = 0
  private speedBytesPerSecond = 0
  private etaSeconds: number | null = null

  constructor(options: MultipartUploadOptions) {
    this.file = options.file
    this.durationSeconds = options.durationSeconds ?? 1800
    this.partSizeBytes = options.partSizeBytes ?? DEFAULT_PART_SIZE_BYTES
    this.maxConcurrency = Math.max(
      1,
      options.maxConcurrency ?? DEFAULT_MAX_CONCURRENCY,
    )
    this.retryDelaysMs = options.retryDelaysMs ?? DEFAULT_RETRY_DELAYS_MS
    this.transport =
      options.transport ??
      createSimulatedMultipartTransport({ partSizeBytes: this.partSizeBytes })
    this.onProgress = options.onProgress
  }

  getSnapshot(): MultipartUploadSnapshot {
    const completedBytes = this.computeCompletedBytes()
    let inFlightTotal = 0
    for (const loaded of this.inFlightBytes.values()) {
      inFlightTotal += loaded
    }
    const uploadedBytes = Math.min(
      this.file.size,
      completedBytes + inFlightTotal,
    )
    const progressPercent =
      this.file.size > 0
        ? Math.min(100, Math.round((uploadedBytes / this.file.size) * 100))
        : this.status === "completed"
          ? 100
          : 0

    return {
      status: this.status,
      mediaId: this.mediaId,
      uploadId: this.uploadId,
      totalBytes: this.file.size,
      uploadedBytes,
      progressPercent,
      totalParts: this.totalParts,
      completedPartsCount: this.completedParts.size,
      activePartsCount: this.activePartsCount,
      speedBytesPerSecond: this.speedBytesPerSecond,
      etaSeconds: this.etaSeconds,
      errorMessage: this.errorMessage,
    }
  }

  private isCanceled(): boolean {
    return this.status === "canceled"
  }

  private computePartByteRange(partNumber: number): PartByteRange {
    const start = (partNumber - 1) * this.partSizeBytes
    const end = Math.min(this.file.size, partNumber * this.partSizeBytes)
    return {
      start,
      end,
      byteLength: Math.max(0, end - start),
    }
  }

  private computeCompletedBytes(): number {
    let total = 0
    for (const partNumber of this.completedParts.keys()) {
      total += this.computePartByteRange(partNumber).byteLength
    }
    return total
  }

  private updateMetricsAndEmit(): void {
    const completedBytes = this.computeCompletedBytes()
    let inFlightTotal = 0
    for (const loaded of this.inFlightBytes.values()) {
      inFlightTotal += loaded
    }
    const currentUploaded = Math.min(
      this.file.size,
      completedBytes + inFlightTotal,
    )

    if (this.status === "uploading" && this.runStartedAt > 0) {
      const elapsedSeconds = Math.max(
        0.05,
        (Date.now() - this.runStartedAt) / 1000,
      )
      const deltaBytes = Math.max(0, currentUploaded - this.bytesAtRunStart)
      this.speedBytesPerSecond = deltaBytes / elapsedSeconds
      const remainingBytes = Math.max(0, this.file.size - currentUploaded)
      this.etaSeconds =
        this.speedBytesPerSecond > 0
          ? remainingBytes / this.speedBytesPerSecond
          : null
    } else if (this.status === "completed") {
      this.etaSeconds = 0
    } else {
      this.speedBytesPerSecond = 0
      this.etaSeconds = null
    }

    this.onProgress?.(this.getSnapshot())
  }

  async start(): Promise<MultipartUploadResult> {
    const validation = validateMediaFile(this.file, this.durationSeconds)
    if (!validation.valid) {
      this.status = "error"
      this.errorMessage = validation.error || "Arquivo inválido."
      this.updateMetricsAndEmit()
      throw new Error(this.errorMessage)
    }

    if (!this.mediaId || !this.uploadId) {
      const initRes = await this.transport.initUpload({
        filename: this.file.name,
        contentType: this.file.type || "application/octet-stream",
        sizeBytes: this.file.size,
        durationSeconds: this.durationSeconds,
      })
      this.mediaId = initRes.mediaId
      this.uploadId = initRes.uploadId
      this.totalParts = initRes.totalParts
    }

    return this.executePendingParts()
  }

  async resume(): Promise<MultipartUploadResult> {
    if (!this.mediaId || !this.uploadId) {
      return this.start()
    }
    return this.executePendingParts()
  }

  async cancel(): Promise<void> {
    this.status = "canceled"
    this.errorMessage = null
    this.abortController?.abort()
    this.inFlightBytes.clear()
    this.activePartsCount = 0
    const targetMediaId = this.mediaId
    this.updateMetricsAndEmit()

    if (targetMediaId) {
      await this.transport.abortUpload(targetMediaId).catch(() => undefined)
    }
  }

  private async executePendingParts(): Promise<MultipartUploadResult> {
    if (!this.mediaId || !this.uploadId) {
      throw new Error("Sessão de upload multipart não inicializada.")
    }

    const pendingPartNumbers: number[] = []
    for (let part = 1; part <= this.totalParts; part += 1) {
      if (!this.completedParts.has(part)) {
        pendingPartNumbers.push(part)
      }
    }

    this.status = "uploading"
    this.errorMessage = null
    this.abortController = new AbortController()
    this.runStartedAt = Date.now()
    this.bytesAtRunStart = this.computeCompletedBytes()
    this.updateMetricsAndEmit()

    const signal = this.abortController.signal

    try {
      const presignedList =
        pendingPartNumbers.length > 0
          ? await this.transport.presignParts(this.mediaId, pendingPartNumbers)
          : []
      const urlByPart = new Map<number, string>(
        presignedList.map((item) => [item.partNumber, item.url]),
      )

      const queue = [...pendingPartNumbers]
      const failure: FailureHolder = { error: null }

      const worker = async (): Promise<void> => {
        while (queue.length > 0 && !signal.aborted && !failure.error) {
          const partNumber = queue.shift()
          if (partNumber === undefined) break

          const url = urlByPart.get(partNumber)
          if (!url) {
            failure.error = new Error(
              `URL pré-assinada ausente para a parte ${partNumber}.`,
            )
            this.abortController?.abort()
            break
          }

          this.activePartsCount += 1
          this.updateMetricsAndEmit()

          try {
            const result = await this.uploadPartWithRetry(
              partNumber,
              url,
              signal,
            )
            this.completedParts.set(partNumber, result.etag)
            this.inFlightBytes.delete(partNumber)
          } catch (error) {
            this.inFlightBytes.delete(partNumber)
            if (!this.isCanceled() && !failure.error) {
              failure.error =
                error instanceof Error
                  ? error
                  : new Error("Falha de rede durante o envio da parte.")
              this.abortController?.abort()
            }
          } finally {
            this.activePartsCount = Math.max(0, this.activePartsCount - 1)
            this.updateMetricsAndEmit()
          }
        }
      }

      const workersCount = Math.min(
        this.maxConcurrency,
        Math.max(1, pendingPartNumbers.length),
      )
      await Promise.all(Array.from({ length: workersCount }, () => worker()))

      if (this.isCanceled()) {
        throw new DOMException("Upload cancelado pelo usuário.", "AbortError")
      }

      if (failure.error) {
        this.status = "paused"
        this.errorMessage =
          failure.error.message ||
          "Conexão interrompida. Clique em Retomar envio para continuar de onde parou."
        this.updateMetricsAndEmit()
        throw failure.error
      }

      const orderedParts: CompletedPart[] = Array.from(
        this.completedParts.entries(),
      )
        .sort((a, b) => a[0] - b[0])
        .map(([partNumber, etag]) => ({ partNumber, etag }))

      await this.transport.completeUpload(this.mediaId, orderedParts)
      this.status = "completed"
      this.errorMessage = null
      this.updateMetricsAndEmit()

      return {
        mediaId: this.mediaId,
        uploadId: this.uploadId,
        totalParts: this.totalParts,
        completedParts: orderedParts,
      }
    } catch (error) {
      if (!this.isCanceled() && this.status !== "paused") {
        this.status = "paused"
        this.errorMessage =
          error instanceof Error
            ? error.message
            : "Falha de conexão durante o envio. Retome o upload."
        this.updateMetricsAndEmit()
      }
      throw error
    }
  }

  private async uploadPartWithRetry(
    partNumber: number,
    url: string,
    signal: AbortSignal,
  ): Promise<UploadPartResult> {
    const range = this.computePartByteRange(partNumber)
    const blob = this.file.slice(range.start, range.end)
    let attempt = 0

    while (true) {
      if (signal.aborted) {
        throw new DOMException("Upload cancelado", "AbortError")
      }
      try {
        return await this.transport.uploadPart({
          mediaId: this.mediaId!,
          uploadId: this.uploadId!,
          partNumber,
          url,
          blob,
          byteLength: range.byteLength,
          signal,
          onProgress: (loadedBytes) => {
            this.inFlightBytes.set(
              partNumber,
              Math.min(range.byteLength, Math.max(0, loadedBytes)),
            )
            this.updateMetricsAndEmit()
          },
        })
      } catch (error) {
        if (signal.aborted || this.isCanceled()) {
          throw error
        }
        if (attempt >= this.retryDelaysMs.length) {
          throw error
        }
        const delayMs = this.retryDelaysMs[attempt] ?? 1000
        attempt += 1
        await sleep(delayMs, signal)
      }
    }
  }
}
