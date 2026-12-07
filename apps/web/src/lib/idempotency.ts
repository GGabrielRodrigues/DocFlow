/**
 * Gera uma chave de idempotência usando exclusivamente APIs criptográficas
 * (`crypto.randomUUID` ou `crypto.getRandomValues`).
 */
export function newIdempotencyKey(): string {
  if (
    typeof crypto !== "undefined" &&
    typeof crypto.randomUUID === "function"
  ) {
    return crypto.randomUUID()
  }
  const bytes = new Uint8Array(16)
  crypto.getRandomValues(bytes)
  const hex = Array.from(bytes, (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("")
  return `${Date.now()}-${hex}`
}
