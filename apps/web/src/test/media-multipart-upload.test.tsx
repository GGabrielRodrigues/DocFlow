import { fireEvent, render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import type { User } from "@/lib/types"
import { MultipartUploadModal } from "@/modules/media/MultipartUploadModal"
import {
  type CompletedPart,
  DEFAULT_PART_SIZE_BYTES,
  MAX_MEDIA_SIZE_BYTES,
  MultipartUploadController,
  type MultipartUploadSnapshot,
  type MultipartUploadTransport,
  type UploadPartInput,
  type UploadPartResult,
  validateMediaFile,
} from "@/modules/media/multipart-upload"

const testUser: User = {
  id: "user-demo-admin",
  institutionId: "inst-demo",
  name: "Marina Carvalho",
  email: "marina@demo.com",
  role: "Administrador da instituição",
  status: "Ativo",
}

function createSizedFile(name: string, type: string, sizeBytes: number): File {
  const file = new File(["mock-content"], name, { type })
  Object.defineProperty(file, "size", { value: sizeBytes })
  Object.defineProperty(file, "slice", {
    value: (start?: number, end?: number) => {
      const length = Math.max(0, (end ?? sizeBytes) - (start ?? 0))
      return new Blob([new Uint8Array(Math.min(length, 16))])
    },
  })
  return file
}

describe("Upload multipart de mídia até 10 GB (FE-06 — RF-05, RF-06, RN-05)", () => {
  it("valida limite de 10 GB, formatos permitidos e duração máxima de 2h30 antes de enviar", () => {
    const oversized = createSizedFile(
      "reuniao-gigante.mp4",
      "video/mp4",
      MAX_MEDIA_SIZE_BYTES + 1024,
    )
    const oversizedResult = validateMediaFile(oversized)
    expect(oversizedResult.valid).toBe(false)
    expect(oversizedResult.error).toMatch(/excede o limite máximo de 10 GB/i)

    const invalidFormat = createSizedFile(
      "documento.pdf",
      "application/pdf",
      10 * 1024 * 1024,
    )
    const invalidFormatResult = validateMediaFile(invalidFormat)
    expect(invalidFormatResult.valid).toBe(false)
    expect(invalidFormatResult.error).toMatch(/Formato não suportado/i)

    const validVideo = createSizedFile(
      "reuniao-longa.mkv",
      "video/x-matroska",
      2 * 1024 * 1024 * 1024,
    )
    const tooLongResult = validateMediaFile(validVideo, 9100)
    expect(tooLongResult.valid).toBe(false)
    expect(tooLongResult.error).toMatch(/2h30/i)

    const validAudio = createSizedFile(
      "audiencia.flac",
      "audio/flac",
      500 * 1024 * 1024,
    )
    expect(validateMediaFile(validAudio, 3600)).toEqual({ valid: true })
  })

  it("envia arquivo grande (320 MB em 7 partes de 50 MB) respeitando paralelismo máximo de 3 partes", async () => {
    const fileSize = 320 * 1024 * 1024 // 320 MiB => 7 partes de 50 MiB
    const largeFile = createSizedFile(
      "assembleia-geral.mp4",
      "video/mp4",
      fileSize,
    )

    let activeCount = 0
    let peakConcurrency = 0
    const uploadedPartNumbers: number[] = []
    let completedPayload: CompletedPart[] = []

    const transport: MultipartUploadTransport = {
      initUpload: vi.fn(async () => ({
        mediaId: "media-large-1",
        uploadId: "upload-large-1",
        partSize: DEFAULT_PART_SIZE_BYTES,
        totalParts: 7,
      })),
      presignParts: vi.fn(async (_mediaId: string, partNumbers: number[]) =>
        partNumbers.map((partNumber: number) => ({
          partNumber,
          url: `https://s3.local/part/${partNumber}`,
        })),
      ),
      uploadPart: vi.fn(async (input: UploadPartInput) => {
        activeCount += 1
        peakConcurrency = Math.max(peakConcurrency, activeCount)
        await new Promise((resolve) => setTimeout(resolve, 15))
        input.onProgress(input.byteLength)
        activeCount -= 1
        uploadedPartNumbers.push(input.partNumber)
        return { etag: `etag-${input.partNumber}` }
      }),
      completeUpload: vi.fn(async (_mediaId, parts) => {
        completedPayload = parts
      }),
      abortUpload: vi.fn(async () => undefined),
    }

    const snapshots: MultipartUploadSnapshot[] = []
    const controller = new MultipartUploadController({
      file: largeFile,
      transport,
      partSizeBytes: DEFAULT_PART_SIZE_BYTES,
      maxConcurrency: 3,
      retryDelaysMs: [],
      onProgress: (snap) => snapshots.push(snap),
    })

    const result = await controller.start()

    expect(result.totalParts).toBe(7)
    expect(peakConcurrency).toBeLessThanOrEqual(3)
    expect(peakConcurrency).toBeGreaterThan(1)
    expect(uploadedPartNumbers.sort((a, b) => a - b)).toEqual([
      1, 2, 3, 4, 5, 6, 7,
    ])
    expect(completedPayload).toHaveLength(7)
    expect(completedPayload[0]).toEqual({ partNumber: 1, etag: "etag-1" })
    expect(completedPayload[6]).toEqual({ partNumber: 7, etag: "etag-7" })
    expect(snapshots[snapshots.length - 1]?.progressPercent).toBe(100)
    expect(snapshots[snapshots.length - 1]?.status).toBe("completed")
  })

  it("retoma o upload após perda de conexão sem reenviar partes já concluídas e exibe progresso/velocidade/ETA", async () => {
    const user = userEvent.setup()
    const fileSize = 250 * 1024 * 1024 // 5 partes de 50 MiB
    const largeFile = createSizedFile(
      "sessao-plenaria.mp4",
      "video/mp4",
      fileSize,
    )

    let failPartThreeOnce = true
    const uploadedPartsHistory: number[] = []
    const onCompleted = vi.fn()
    const onClose = vi.fn()

    const transport: MultipartUploadTransport = {
      initUpload: vi.fn(async () => ({
        mediaId: "media-resume-1",
        uploadId: "upload-resume-1",
        partSize: DEFAULT_PART_SIZE_BYTES,
        totalParts: 5,
      })),
      presignParts: vi.fn(async (_mediaId: string, partNumbers: number[]) =>
        partNumbers.map((partNumber: number) => ({
          partNumber,
          url: `https://s3.local/resume/${partNumber}`,
        })),
      ),
      uploadPart: vi.fn(async (input: UploadPartInput) => {
        if (input.partNumber === 3 && failPartThreeOnce) {
          failPartThreeOnce = false
          throw new Error("Queda de conexão detectada na parte 3.")
        }
        await new Promise((resolve) => setTimeout(resolve, 10))
        input.onProgress(input.byteLength)
        uploadedPartsHistory.push(input.partNumber)
        return { etag: `etag-r-${input.partNumber}` }
      }),
      completeUpload: vi.fn(async () => undefined),
      abortUpload: vi.fn(async () => undefined),
    }

    render(
      <MultipartUploadModal
        currentUser={testUser}
        transport={transport}
        partSizeBytes={DEFAULT_PART_SIZE_BYTES}
        maxConcurrency={1}
        retryDelaysMs={[]}
        onCompleted={onCompleted}
        onClose={onClose}
      />,
    )

    const fileInput = document.querySelector(
      'input[type="file"]',
    ) as HTMLInputElement
    fireEvent.change(fileInput, { target: { files: [largeFile] } })

    expect(
      screen.getByText(/Será enviado em 5 partes de até/i),
    ).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: /Iniciar envio/i }))

    // Deve pausar após a falha na parte 3 preservando as partes 1 e 2
    await waitFor(() => {
      expect(
        screen.getByText(/Upload pausado por queda de conexão/i),
      ).toBeInTheDocument()
    })
    expect(screen.getByText("2 de 5")).toBeInTheDocument()
    expect(screen.getByTestId("upload-speed")).toBeInTheDocument()
    expect(screen.getByTestId("upload-eta")).toHaveTextContent("Pausado")

    // Retoma o envio: deve enviar apenas as partes 3, 4 e 5
    await user.click(screen.getByRole("button", { name: /Retomar envio/i }))

    await waitFor(() => {
      expect(onCompleted).toHaveBeenCalledTimes(1)
    })

    expect(transport.initUpload).toHaveBeenCalledTimes(1)
    expect(uploadedPartsHistory).toEqual([1, 2, 3, 4, 5])
    expect(transport.completeUpload).toHaveBeenCalledWith("media-resume-1", [
      { partNumber: 1, etag: "etag-r-1" },
      { partNumber: 2, etag: "etag-r-2" },
      { partNumber: 3, etag: "etag-r-3" },
      { partNumber: 4, etag: "etag-r-4" },
      { partNumber: 5, etag: "etag-r-5" },
    ])
  })

  it("permite cancelar um upload multipart em andamento e aborta as partes no servidor", async () => {
    const user = userEvent.setup()
    const fileSize = 150 * 1024 * 1024 // 3 partes
    const file = createSizedFile("conselho-cancel.mp4", "video/mp4", fileSize)

    const onClose = vi.fn()
    const onNotify = vi.fn()
    const abortUpload = vi.fn(async () => undefined)

    const transport: MultipartUploadTransport = {
      initUpload: vi.fn(async () => ({
        mediaId: "media-cancel-1",
        uploadId: "upload-cancel-1",
        partSize: DEFAULT_PART_SIZE_BYTES,
        totalParts: 3,
      })),
      presignParts: vi.fn(async (_mediaId: string, partNumbers: number[]) =>
        partNumbers.map((partNumber: number) => ({
          partNumber,
          url: `https://s3.local/cancel/${partNumber}`,
        })),
      ),
      uploadPart: vi.fn(
        (input: UploadPartInput) =>
          new Promise<UploadPartResult>((_resolve, reject) => {
            input.signal.addEventListener("abort", () => {
              reject(new DOMException("Cancelado", "AbortError"))
            })
          }),
      ),
      completeUpload: vi.fn(async () => undefined),
      abortUpload,
    }

    render(
      <MultipartUploadModal
        currentUser={testUser}
        transport={transport}
        partSizeBytes={DEFAULT_PART_SIZE_BYTES}
        maxConcurrency={2}
        retryDelaysMs={[]}
        onCompleted={vi.fn()}
        onClose={onClose}
        onNotify={onNotify}
      />,
    )

    const fileInput = document.querySelector(
      'input[type="file"]',
    ) as HTMLInputElement
    fireEvent.change(fileInput, { target: { files: [file] } })

    await user.click(screen.getByRole("button", { name: /Iniciar envio/i }))

    const cancelButton = await screen.findByRole("button", {
      name: /Cancelar upload/i,
    })
    await user.click(cancelButton)

    await waitFor(() => {
      expect(abortUpload).toHaveBeenCalledWith("media-cancel-1")
    })
    expect(onClose).toHaveBeenCalled()
    expect(onNotify).toHaveBeenCalledWith(
      "Upload cancelado e partes temporárias descartadas.",
    )
  })
})

