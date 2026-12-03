import type { ExtractedField } from "@/lib/types"

export type FieldStatusTone = "danger" | "warn" | "ok"

/**
 * Obrigatório sem valor bloqueia o envio para validação: vermelho. Ambíguo ou
 * opcional pendente pede atenção, mas não bloqueia: âmbar.
 */
export function fieldStatusTone(
  field: Pick<ExtractedField, "status" | "required">,
): FieldStatusTone {
  if (field.status === "Pendente") return field.required ? "danger" : "warn"
  if (field.status === "Ambíguo") return "warn"
  return "ok"
}

export function fieldNeedsAttention(
  field: Pick<ExtractedField, "status">,
): boolean {
  return field.status === "Pendente" || field.status === "Ambíguo"
}

export function fieldCardClassName(
  field: Pick<ExtractedField, "status" | "required">,
): string {
  const tone = fieldStatusTone(field)
  if (tone === "danger")
    return "extracted-field-card extracted-field-card--danger"
  if (tone === "warn")
    return "extracted-field-card extracted-field-card--attention"
  return "extracted-field-card"
}

export function fieldValuePlaceholder(
  field: Pick<ExtractedField, "format" | "status">,
): string {
  if (field.format === "Data")
    return "Informe a data (AAAA-MM-DD ou DD/MM/AAAA)..."
  if (field.format === "Lista") return "Informe um item por linha..."
  if (field.status === "Pendente") {
    return "Não encontrado nas transcrições — informe o valor manualmente..."
  }
  return "Revise ou edite o valor extraído..."
}

export function FieldStatusPills({
  field,
}: {
  field: Pick<ExtractedField, "status" | "required" | "confidence">
}) {
  return (
    <div className="extracted-field-card__badges">
      <span className="status-pill">
        {field.required ? "Obrigatório" : "Opcional"}
      </span>
      <span className={`status-pill status-pill--${fieldStatusTone(field)}`}>
        {field.status}
      </span>
      {typeof field.confidence === "number" && (
        <small className="muted">
          Confiança: {Math.round(field.confidence * 100)}%
        </small>
      )}
    </div>
  )
}
