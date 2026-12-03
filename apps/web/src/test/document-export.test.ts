import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import {
  exportDocumentLocalMock,
  exportDocumentViaApi,
  findPendingFieldLabels,
} from "@/modules/documents/document-export"
import {
  fetchApiDocumentExportStatus,
  requestApiDocumentExport,
} from "@/modules/documents/documents-api"

vi.mock("@/modules/documents/documents-api", () => ({
  requestApiDocumentExport: vi.fn(),
  fetchApiDocumentExportStatus: vi.fn(),
}))

const requestExport = vi.mocked(requestApiDocumentExport)
const fetchStatus = vi.mocked(fetchApiDocumentExportStatus)

function exportStatus(overrides: Record<string, unknown>) {
  return {
    job_id: "job-1",
    state: "PENDING",
    version_number: 3,
    download_url: null,
    error: null,
    ...overrides,
  } as unknown as Awaited<ReturnType<typeof requestApiDocumentExport>>
}

let click: ReturnType<typeof vi.spyOn>

beforeEach(() => {
  click = vi
    .spyOn(HTMLAnchorElement.prototype, "click")
    .mockImplementation(() => undefined)
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  requestExport.mockReset()
  fetchStatus.mockReset()
})

describe("exportDocumentViaApi", () => {
  it("acompanha o job até concluir e baixa com nome sem acentos nem hífens nas pontas", async () => {
    requestExport.mockResolvedValue(exportStatus({ state: "RUNNING" }))
    fetchStatus.mockResolvedValue(
      exportStatus({ state: "COMPLETED", download_url: "https://s3/doc.pdf" }),
    )

    const result = await exportDocumentViaApi(
      "doc-1",
      "  Ata da Reunião!  ",
      3,
      "PDF",
      0,
    )

    expect(fetchStatus).toHaveBeenCalledWith("doc-1", "job-1")
    expect(result).toEqual({
      format: "PDF",
      downloadUrl: "https://s3/doc.pdf",
      fileName: "ata-da-reuniao-v3.pdf",
    })
    expect(click).toHaveBeenCalledTimes(1)
  })

  it("usa a mensagem do servidor quando a exportação falha", async () => {
    requestExport.mockResolvedValue(
      exportStatus({ state: "FAILED", error: "Modelo inválido" }),
    )

    await expect(
      exportDocumentViaApi("doc-1", "Ata", 3, "DOCX", 0),
    ).rejects.toThrow("Modelo inválido")
  })

  it("avisa quando a exportação foi cancelada", async () => {
    requestExport.mockResolvedValue(exportStatus({ state: "CANCELED" }))

    await expect(
      exportDocumentViaApi("doc-1", "Ata", 3, "DOCX", 0),
    ).rejects.toThrow("A exportação do documento foi cancelada.")
  })

  it("desiste depois de 60 consultas sem conclusão", async () => {
    requestExport.mockResolvedValue(exportStatus({ state: "RUNNING" }))
    fetchStatus.mockResolvedValue(exportStatus({ state: "RUNNING" }))

    await expect(
      exportDocumentViaApi("doc-1", "Ata", 3, "DOCX", 0),
    ).rejects.toThrow("demorando mais que o esperado")
    expect(fetchStatus).toHaveBeenCalledTimes(60)
  })
})

describe("exportDocumentLocalMock", () => {
  it("gera o arquivo local e baixa pelo object URL", () => {
    const createObjectURL = vi.fn().mockReturnValue("blob:doc")
    const revokeObjectURL = vi.fn()
    vi.stubGlobal(
      "URL",
      Object.assign(URL, { createObjectURL, revokeObjectURL }),
    )

    const fileName = exportDocumentLocalMock(
      "Plano de Aula",
      { pauta: "Revisão" },
      "PDF",
    )

    expect(fileName).toBe("plano-de-aula.pdf")
    expect(createObjectURL.mock.calls[0][0]).toBeInstanceOf(Blob)
    expect((createObjectURL.mock.calls[0][0] as Blob).type).toBe(
      "application/pdf",
    )
    expect(click).toHaveBeenCalledTimes(1)
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:doc")
  })

  it("cai no nome padrão quando o título não tem letras nem números", () => {
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: undefined }))

    expect(exportDocumentLocalMock("!!!", {}, "DOCX")).toBe("documento.docx")
    expect(click).not.toHaveBeenCalled()
  })
})

describe("findPendingFieldLabels", () => {
  it("lista campos pendentes ou ambíguos, usando o rótulo ou a chave legível", () => {
    expect(
      findPendingFieldLabels({
        data_reuniao: { status: "PENDING", label: " Data da reunião " },
        local_evento: { status: "AMBIGUOUS" },
        pauta: { status: "FILLED", label: "Pauta" },
        observacoes: null,
        lista: ["não é campo"],
      }),
    ).toEqual(["Data da reunião", "local evento"])
  })

  it("devolve lista vazia sem campos extraídos", () => {
    expect(findPendingFieldLabels(undefined)).toEqual([])
  })
})
