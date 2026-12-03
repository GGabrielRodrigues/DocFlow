import type { DocumentDetail } from "@/lib/api-schema.gen"
import type {
  ExtractedField,
  ExtractedFieldStatus,
  FieldEvidence,
  Template,
  TemplateField,
  TemplateFieldFormat,
  TranscriptItem,
  TranscriptSegment,
} from "@/lib/types"
import { formatMilliseconds } from "@/modules/transcripts/transcripts-api"

interface FlatSegment {
  transcript: TranscriptItem
  segment: TranscriptSegment
}

interface RawApiEvidence {
  transcript_id?: unknown
  segment_id?: unknown
  start_ms?: unknown
  end_ms?: unknown
  quote?: unknown
  speaker?: unknown
}

interface RawApiExtractedField {
  value?: unknown
  status?: unknown
  confidence?: unknown
  evidences?: unknown
  missing_reason?: unknown
  ambiguity_reason?: unknown
}

function buildMockEvidence(flat: FlatSegment): FieldEvidence {
  return {
    transcriptId: flat.transcript.id,
    transcriptTitle: flat.transcript.title,
    segmentId: flat.segment.id,
    speaker: flat.segment.speaker,
    startTime: flat.segment.startTime,
    endTime: flat.segment.endTime,
    excerpt: flat.segment.text,
  }
}

function extractMockField(
  field: TemplateField,
  flatSegments: FlatSegment[],
  extraContext: string,
): ExtractedField {
  const keyLower = `${field.key} ${field.label}`.toLowerCase()
  const normalizedExtra = extraContext.trim()

  if (keyLower.includes("participante") || keyLower.includes("presente")) {
    if (flatSegments.length > 0) {
      const speakers = Array.from(
        new Set(flatSegments.map((item) => item.segment.speaker)),
      )
      const firstSeg = flatSegments[0]!
      const evidence = buildMockEvidence(firstSeg)
      return {
        key: field.key,
        label: field.label,
        format: field.format,
        required: field.required,
        value: speakers.join(", "),
        status: "Preenchido",
        confidence: firstSeg.segment.confidence,
        evidence,
        evidences: [evidence],
      }
    }
  }

  if (keyLower.includes("pauta") || keyLower.includes("assunto")) {
    const match =
      flatSegments.find((item) =>
        /pauta|calendário|planejamento|reunião/i.test(item.segment.text),
      ) ?? flatSegments[0]
    if (match) {
      const evidence = buildMockEvidence(match)
      return {
        key: field.key,
        label: field.label,
        format: field.format,
        required: field.required,
        value: match.segment.text,
        status: "Preenchido",
        confidence: match.segment.confidence,
        evidence,
        evidences: [evidence],
      }
    }
  }

  if (
    keyLower.includes("encaminhamento") ||
    keyLower.includes("decis") ||
    keyLower.includes("valor") ||
    keyLower.includes("corpo")
  ) {
    const lowConfMatch = flatSegments.find(
      (item) => item.segment.confidence < 0.85,
    )
    if (lowConfMatch) {
      const evidence = buildMockEvidence(lowConfMatch)
      return {
        key: field.key,
        label: field.label,
        format: field.format,
        required: field.required,
        value: lowConfMatch.segment.text,
        status: "Ambíguo",
        confidence: lowConfMatch.segment.confidence,
        evidence,
        evidences: [evidence],
        ambiguityNote:
          "Trecho com baixa confiança na transcrição. Confirme os valores e prazos antes de validar.",
      }
    }
    const fallbackSeg = flatSegments[1] ?? flatSegments[0]
    if (fallbackSeg) {
      const evidence = buildMockEvidence(fallbackSeg)
      return {
        key: field.key,
        label: field.label,
        format: field.format,
        required: field.required,
        value: fallbackSeg.segment.text,
        status: "Preenchido",
        confidence: fallbackSeg.segment.confidence,
        evidence,
        evidences: [evidence],
      }
    }
  }

  if (field.format === "Data" || keyLower.includes("data")) {
    const isoMatch = normalizedExtra.match(/\b\d{4}-\d{2}-\d{2}\b/)
    const brMatch = normalizedExtra.match(/\b\d{2}\/\d{2}\/\d{4}\b/)
    const foundDate = isoMatch?.[0] ?? brMatch?.[0]
    if (foundDate) {
      return {
        key: field.key,
        label: field.label,
        format: field.format,
        required: field.required,
        value: foundDate,
        status: "Preenchido",
        confidence: 0.99,
      }
    }
  }

  // Sem evidência nas fontes — a IA nunca inventa valores (RN-08).
  return {
    key: field.key,
    label: field.label,
    format: field.format,
    required: field.required,
    value: "",
    status: "Pendente",
    confidence: null,
    missingNote:
      "A transcrição não contém evidência suficiente para este campo.",
  }
}

export function generateDocumentFields(
  template: Template,
  selectedTranscripts: TranscriptItem[],
  extraContext: string,
): ExtractedField[] {
  const latestVersion = template.versions?.[template.versions.length - 1]
  const schemaFields: TemplateField[] =
    latestVersion?.fields && latestVersion.fields.length > 0
      ? latestVersion.fields
      : [
          {
            id: "default-1",
            key: "resumo",
            label: "Resumo principal",
            format: "Texto",
            required: true,
          },
        ]

  const flatSegments: FlatSegment[] = selectedTranscripts.flatMap(
    (transcript) =>
      transcript.segments.map((segment) => ({ transcript, segment })),
  )

  return schemaFields.map((field) =>
    extractMockField(field, flatSegments, extraContext),
  )
}

export function renderDocumentFromFields(
  template: Template,
  title: string,
  fields: ExtractedField[],
  extraContext: string,
): string {
  const lines = [
    `${title}`,
    `Modelo: ${template.name} (v${template.currentVersion ?? 1})`,
    "",
  ]

  for (const field of fields) {
    lines.push(
      `${field.label}: ${field.value.trim() || "[Pendente de preenchimento]"}`,
    )
  }

  if (extraContext.trim()) {
    lines.push("", `Informações complementares: ${extraContext.trim()}`)
  }

  return lines.join("\n")
}

function mapApiFieldStatus(rawStatus: unknown): ExtractedFieldStatus {
  if (rawStatus === "FILLED") return "Preenchido"
  if (rawStatus === "AMBIGUOUS") return "Ambíguo"
  return "Pendente"
}

function formatApiFieldValue(rawValue: unknown): string {
  if (rawValue === null || rawValue === undefined) return ""
  if (Array.isArray(rawValue)) {
    return rawValue
      .map((item) => String(item).trim())
      .filter(Boolean)
      .join("\n")
  }
  return String(rawValue)
}

function humanizeFieldKey(key: string): string {
  const cleaned = key.replace(/_/g, " ").trim()
  if (!cleaned) return key
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1)
}

function mapApiEvidences(
  rawEvidences: unknown,
  transcriptTitlesById: Record<string, string>,
): FieldEvidence[] {
  if (!Array.isArray(rawEvidences)) return []
  const mapped: FieldEvidence[] = []
  for (const item of rawEvidences) {
    if (!item || typeof item !== "object") continue
    const ev = item as RawApiEvidence
    const transcriptId =
      typeof ev.transcript_id === "string" ? ev.transcript_id : ""
    const segmentId = typeof ev.segment_id === "string" ? ev.segment_id : ""
    const quote = typeof ev.quote === "string" ? ev.quote : ""
    if (!quote) continue
    const startMs = typeof ev.start_ms === "number" ? ev.start_ms : 0
    const endMs = typeof ev.end_ms === "number" ? ev.end_ms : startMs
    mapped.push({
      transcriptId,
      transcriptTitle:
        transcriptTitlesById[transcriptId] ?? "Transcrição de origem",
      segmentId,
      speaker: typeof ev.speaker === "string" ? ev.speaker : "Trecho citado",
      startTime: formatMilliseconds(startMs),
      endTime: formatMilliseconds(endMs),
      excerpt: quote,
    })
  }
  return mapped
}

/**
 * Converte `current_version.extracted_fields` da API (`DocumentDetail`) para
 * a lista de campos revisáveis na tela do passo 4 (FE-12).
 */
export function mapApiExtractedFields(
  detail: DocumentDetail,
  templateFields: TemplateField[],
  transcriptTitlesById: Record<string, string>,
): ExtractedField[] {
  const rawRecord = (detail.current_version.extracted_fields ?? {}) as Record<
    string,
    unknown
  >
  const schemaByKey = new Map(templateFields.map((field) => [field.key, field]))

  const orderedKeys: string[] = []
  for (const field of templateFields) {
    if (field.key in rawRecord) {
      orderedKeys.push(field.key)
    }
  }
  for (const key of Object.keys(rawRecord)) {
    if (!orderedKeys.includes(key)) {
      orderedKeys.push(key)
    }
  }

  return orderedKeys.map((key) => {
    const schema = schemaByKey.get(key)
    const raw = rawRecord[key]
    const entry: RawApiExtractedField =
      raw && typeof raw === "object" && !Array.isArray(raw)
        ? (raw as RawApiExtractedField)
        : { value: raw, status: raw ? "FILLED" : "PENDING", confidence: 1 }

    const status = mapApiFieldStatus(entry.status)
    const evidences = mapApiEvidences(entry.evidences, transcriptTitlesById)
    const format: TemplateFieldFormat =
      schema?.format ?? (Array.isArray(entry.value) ? "Lista" : "Texto")
    const confidence =
      typeof entry.confidence === "number" &&
      (status !== "Pendente" || entry.confidence > 0)
        ? entry.confidence
        : null

    return {
      key,
      label: schema?.label ?? humanizeFieldKey(key),
      format,
      required: schema?.required ?? true,
      value: formatApiFieldValue(entry.value),
      status,
      confidence,
      evidences,
      evidence: evidences[0],
      missingNote:
        typeof entry.missing_reason === "string"
          ? entry.missing_reason
          : undefined,
      ambiguityNote:
        typeof entry.ambiguity_reason === "string"
          ? entry.ambiguity_reason
          : undefined,
    }
  })
}

/**
 * Normaliza o valor digitado no formulário para o formato validado por
 * `PATCH /api/v1/documents/{document_id}/fields/{field_key}`.
 */
export function serializeFieldValueForApi(
  field: Pick<ExtractedField, "format">,
  rawText: string,
): string | string[] {
  const trimmed = rawText.trim()
  if (field.format === "Lista") {
    return trimmed
      .split(/\r?\n|;/)
      .map((item) => item.replace(/^[-•*]\s*/, "").trim())
      .filter(Boolean)
  }
  if (field.format === "Data") {
    const brMatch = trimmed.match(/^(\d{2})\/(\d{2})\/(\d{4})$/)
    if (brMatch) {
      return `${brMatch[3]}-${brMatch[2]}-${brMatch[1]}`
    }
  }
  return trimmed
}
