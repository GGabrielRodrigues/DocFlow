import {
  type DocumentExportFormat,
  fetchApiDocumentExportStatus,
  requestApiDocumentExport,
} from "./documents-api"

export interface ExportDocumentResult {
  format: DocumentExportFormat
  downloadUrl: string
  fileName: string
}

function slugifyFileName(title: string): string {
  const base = title
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    // O replace anterior já junta sequências em um hífen só: basta tirar um em cada ponta
    // (o padrão com "+" tinha backtracking super-linear, regra S8786 do Sonar).
    .replace(/^-|-$/g, "")
  return base || "documento"
}

export function triggerUrlDownload(url: string, fileName: string): void {
  if (typeof document === "undefined") return
  const link = document.createElement("a")
  link.href = url
  link.download = fileName
  link.rel = "noopener noreferrer"
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}

function waitMs(ms: number): Promise<void> {
  return new Promise((resolve) => {
    window.setTimeout(resolve, ms)
  })
}

/**
 * Solicita a exportação DOCX/PDF pela API, acompanha o job por polling até
 * concluir e inicia o download pela URL assinada devolvida pelo servidor.
 */
export async function exportDocumentViaApi(
  documentId: string,
  title: string,
  expectedVersionNumber: number,
  format: DocumentExportFormat,
  pollIntervalMs = 1000,
): Promise<ExportDocumentResult> {
  let status = await requestApiDocumentExport(
    documentId,
    expectedVersionNumber,
    format,
  )

  for (let attempt = 0; attempt < 60; attempt += 1) {
    if (status.state === "COMPLETED" && status.download_url) {
      const ext = format.toLowerCase()
      const fileName = `${slugifyFileName(title)}-v${status.version_number}.${ext}`
      triggerUrlDownload(status.download_url, fileName)
      return {
        format,
        downloadUrl: status.download_url,
        fileName,
      }
    }
    if (status.state === "FAILED" || status.state === "CANCELED") {
      throw new Error(
        status.error ||
          (status.state === "CANCELED"
            ? "A exportação do documento foi cancelada."
            : "Falha ao exportar o documento."),
      )
    }
    await waitMs(pollIntervalMs)
    status = await fetchApiDocumentExportStatus(documentId, status.job_id)
  }

  throw new Error(
    "A exportação está demorando mais que o esperado. Tente novamente em instantes.",
  )
}

/**
 * Exportação local para o modo mock/demonstração.
 */
export function exportDocumentLocalMock(
  title: string,
  sections: Record<string, string>,
  format: DocumentExportFormat,
): string {
  const ext = format.toLowerCase()
  const fileName = `${slugifyFileName(title)}.${ext}`
  const body = Object.entries(sections)
    .map(([key, value]) => `${key.toUpperCase()}\n${value}`)
    .join("\n\n")
  const content = `${title}\n\n${body}\n`
  const mime =
    format === "PDF"
      ? "application/pdf"
      : "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

  if (typeof URL !== "undefined" && typeof URL.createObjectURL === "function") {
    const blob = new Blob([content], { type: mime })
    const url = URL.createObjectURL(blob)
    triggerUrlDownload(url, fileName)
    URL.revokeObjectURL(url)
  }
  return fileName
}

interface RawExtractedField {
  status?: unknown
  label?: unknown
}

/**
 * Retorna os nomes/chaves de campos pendentes ou ambíguos presentes no
 * `extracted_fields` da versão atual do documento.
 */
export function findPendingFieldLabels(
  extractedFields: Record<string, unknown> | undefined,
): string[] {
  if (!extractedFields) return []
  const pending: string[] = []
  for (const [key, raw] of Object.entries(extractedFields)) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) continue
    const entry = raw as RawExtractedField
    if (entry.status === "PENDING" || entry.status === "AMBIGUOUS") {
      const label =
        typeof entry.label === "string" && entry.label.trim()
          ? entry.label.trim()
          : key.replace(/_/g, " ")
      pending.push(label)
    }
  }
  return pending
}
