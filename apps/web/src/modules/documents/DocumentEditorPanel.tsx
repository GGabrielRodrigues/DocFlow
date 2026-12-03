import { useEffect, useState } from "react"
import { Icon } from "@/components/Icon"
import { Badge, Button, EmptyState, Field } from "@/components/ui"
import { formatDate } from "@/lib/formatters"
import type { DocumentStatus, ExtractedField, FieldEvidence } from "@/lib/types"
import {
  FieldStatusPills,
  fieldCardClassName,
  fieldValuePlaceholder,
} from "./FieldStatusPills"

export interface EditableDocumentData {
  id: string
  title: string
  status: DocumentStatus
  versionNumber: number
  sections: Record<string, string>
  updatedAt: string
  pendingRequiredFields?: string[]
  /** Campos do modelo com status e evidências, como no passo 4 do assistente. */
  fields?: ExtractedField[]
}

export interface DocumentVersionEntry {
  versionNumber: number
  title: string
  status: DocumentStatus
  changeType: string
  changeNote: string | null
  restoredFromVersionNumber: number | null
  createdAt: string
}

export type ReviewFindingCategory = "INCONSISTENCY" | "ORTHOGRAPHY" | "TEMPLATE_DIVERGENCE"

export type ReviewFindingSeverity = "LOW" | "MEDIUM" | "HIGH"

export interface DocumentReviewFindingItem {
  category: ReviewFindingCategory
  severity: ReviewFindingSeverity
  location: string
  issue: string
  suggestion: string
  evidence: string
}

export interface DocumentReviewData {
  summary: string
  versionNumber: number
  findings: DocumentReviewFindingItem[]
}

export interface DocumentDiffSectionEntry {
  key: string
  before: string | null
  after: string | null
  unifiedDiff: string
}

export interface DocumentDiffData {
  fromVersionNumber: number
  toVersionNumber: number
  titleBefore: string
  titleAfter: string
  titleChanged: boolean
  changedSections: DocumentDiffSectionEntry[]
}

export interface SaveDocumentEditsInput {
  title: string
  sections: Record<string, string>
  changeNote?: string
}

export interface DocumentEditorPanelProps {
  document: EditableDocumentData
  versions: DocumentVersionEntry[]
  versionsLoading?: boolean
  onBack: () => void
  onSave: (input: SaveDocumentEditsInput) => Promise<void>
  onRegenerateSection: (
    sectionKey: string,
    instruction?: string,
  ) => Promise<void>
  onRunReview: () => Promise<DocumentReviewData>
  onApplySuggestion: (
    finding: DocumentReviewFindingItem,
    nextTitle: string,
    nextSections: Record<string, string>,
  ) => Promise<void>
  onCompareVersions: (
    fromVersion: number,
    toVersion: number,
  ) => Promise<DocumentDiffData>
  onRestoreVersion: (sourceVersion: number) => Promise<void>
  onSubmitForValidation?: () => Promise<void>
  onExport?: (format: "DOCX" | "PDF") => Promise<void>
}

type EditorTab = "editor" | "review" | "versions"

const CATEGORY_LABELS: Record<ReviewFindingCategory, string> = {
  INCONSISTENCY: "Inconsistência",
  ORTHOGRAPHY: "Ortografia",
  TEMPLATE_DIVERGENCE: "Aderência ao modelo",
}

const SEVERITY_LABELS: Record<ReviewFindingSeverity, string> = {
  HIGH: "Alta",
  MEDIUM: "Média",
  LOW: "Baixa",
}

const CHANGE_TYPE_LABELS: Record<string, string> = {
  GENERATED: "Gerado por IA",
  EDITED: "Editado",
  SECTION_REGENERATED: "Seção regenerada",
  RESTORED: "Versão restaurada",
  CREATED: "Criado",
}

// Seção de campo sem valor: a API guarda um marcador interno, nunca exibido ao usuário.
const FIELD_PLACEHOLDER_SECTION = /^\[(?:PENDING|AMBIGUOUS):[\s\S]*\]$/

export function isFieldPlaceholderSection(
  content: string | undefined,
): boolean {
  return FIELD_PLACEHOLDER_SECTION.test((content ?? "").trim())
}

function humanizeSectionKey(key: string): string {
  const cleaned = key.replace(/_/g, " ").trim()
  if (!cleaned) return key
  return cleaned.charAt(0).toUpperCase() + cleaned.slice(1)
}

interface TitleFindingTarget {
  kind: "title"
}

interface SectionFindingTarget {
  kind: "section"
  key: string
}

type FindingTarget = TitleFindingTarget | SectionFindingTarget

function resolveFindingTarget(
  location: string,
  sectionKeys: string[],
): FindingTarget {
  const normalized = location.trim().toLowerCase()
  if (
    normalized === "title" ||
    normalized === "título" ||
    normalized === "titulo"
  ) {
    return { kind: "title" }
  }
  const exact = sectionKeys.find((key) => key.toLowerCase() === normalized)
  if (exact) return { kind: "section", key: exact }

  const partial = sectionKeys.find(
    (key) =>
      normalized.includes(key.toLowerCase()) ||
      humanizeSectionKey(key).toLowerCase() === normalized,
  )
  if (partial) return { kind: "section", key: partial }

  return { kind: "section", key: sectionKeys[0] ?? "conteudo" }
}

export function DocumentEditorPanel({
  document: doc,
  versions,
  versionsLoading = false,
  onBack,
  onSave,
  onRegenerateSection,
  onRunReview,
  onApplySuggestion,
  onCompareVersions,
  onRestoreVersion,
  onSubmitForValidation,
  onExport,
}: DocumentEditorPanelProps) {
  const isEditable = doc.status === "Rascunho" || doc.status === "Devolvido"
  const [activeTab, setActiveTab] = useState<EditorTab>("editor")
  const [title, setTitle] = useState(doc.title)
  const [sections, setSections] = useState<Record<string, string>>(doc.sections)
  const [changeNote, setChangeNote] = useState("")
  const [error, setError] = useState("")
  const [saving, setSaving] = useState(false)
  const [submittingValidation, setSubmittingValidation] = useState(false)
  const [exportingFormat, setExportingFormat] = useState<"DOCX" | "PDF" | null>(
    null,
  )

  // Regeneração de seção
  const [regeneratingKey, setRegeneratingKey] = useState<string | null>(null)
  const [regenPromptKey, setRegenPromptKey] = useState<string | null>(null)
  const [regenInstruction, setRegenInstruction] = useState("")

  // Revisão automática
  const [reviewing, setReviewing] = useState(false)
  const [reviewData, setReviewData] = useState<DocumentReviewData | null>(null)
  const [appliedFindingIndices, setAppliedFindingIndices] = useState<number[]>(
    [],
  )
  const [applyingIndex, setApplyingIndex] = useState<number | null>(null)

  // Histórico de versões e comparação
  const [fromVersion, setFromVersion] = useState<number>(
    Math.max(1, doc.versionNumber - 1),
  )
  const [toVersion, setToVersion] = useState<number>(doc.versionNumber)
  const [comparing, setComparing] = useState(false)
  const [diffData, setDiffData] = useState<DocumentDiffData | null>(null)
  const [restoringVersion, setRestoringVersion] = useState<number | null>(null)
  const [openEvidence, setOpenEvidence] = useState<{
    key: string
    evidence: FieldEvidence
  } | null>(null)

  useEffect(() => {
    setTitle(doc.title)
    setSections(doc.sections)
    setToVersion(doc.versionNumber)
    setFromVersion(Math.max(1, doc.versionNumber - 1))
  }, [doc.id, doc.title, doc.sections, doc.versionNumber])

  const sectionKeys = Object.keys(sections)
  const fieldsByKey = new Map(
    (doc.fields ?? []).map((field) => [field.key, field]),
  )

  const handleSave = async () => {
    if (!title.trim()) {
      setError("Informe o título do documento antes de salvar.")
      return
    }
    setError("")
    setSaving(true)
    try {
      // Campo pendente deixado em branco mantém o marcador (a API não aceita seção vazia).
      const sectionsToSave = Object.fromEntries(
        Object.entries(sections).map(([key, content]) => [
          key,
          !content.trim() && isFieldPlaceholderSection(doc.sections[key])
            ? (doc.sections[key] ?? content)
            : content,
        ]),
      )
      await onSave({
        title: title.trim(),
        sections: sectionsToSave,
        changeNote: changeNote.trim() || undefined,
      })
      setChangeNote("")
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível salvar o documento.",
      )
    } finally {
      setSaving(false)
    }
  }

  const handleConfirmRegenerate = async (sectionKey: string) => {
    setError("")
    setRegeneratingKey(sectionKey)
    try {
      await onRegenerateSection(sectionKey, regenInstruction)
      setRegenPromptKey(null)
      setRegenInstruction("")
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível regenerar a seção.",
      )
    } finally {
      setRegeneratingKey(null)
    }
  }

  const handleRunReview = async () => {
    setError("")
    setReviewing(true)
    try {
      const result = await onRunReview()
      setReviewData(result)
      setAppliedFindingIndices([])
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível executar a revisão automática.",
      )
    } finally {
      setReviewing(false)
    }
  }

  const handleApplyFinding = async (
    finding: DocumentReviewFindingItem,
    index: number,
  ) => {
    setError("")
    setApplyingIndex(index)
    try {
      const target = resolveFindingTarget(finding.location, sectionKeys)
      let nextTitle = title
      const nextSections = { ...sections }

      if (target.kind === "title") {
        nextTitle = finding.suggestion
      } else {
        nextSections[target.key] = finding.suggestion
      }

      await onApplySuggestion(finding, nextTitle, nextSections)
      setTitle(nextTitle)
      setSections(nextSections)
      setAppliedFindingIndices((current) =>
        current.includes(index) ? current : [...current, index],
      )
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível aplicar a sugestão.",
      )
    } finally {
      setApplyingIndex(null)
    }
  }

  const handleCompare = async () => {
    if (fromVersion === toVersion) {
      setError("Escolha duas versões diferentes para comparar.")
      return
    }
    setError("")
    setComparing(true)
    try {
      const result = await onCompareVersions(fromVersion, toVersion)
      setDiffData(result)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível comparar as versões selecionadas.",
      )
    } finally {
      setComparing(false)
    }
  }

  const handleRestore = async (versionNumber: number) => {
    setError("")
    setRestoringVersion(versionNumber)
    try {
      await onRestoreVersion(versionNumber)
      setDiffData(null)
      setActiveTab("editor")
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível restaurar a versão selecionada.",
      )
    } finally {
      setRestoringVersion(null)
    }
  }

  const handleSubmitValidation = async () => {
    if (!onSubmitForValidation) return
    const pendingFields = doc.pendingRequiredFields ?? []
    if (pendingFields.length > 0) {
      setError(
        `Complete os campos obrigatórios pendentes antes de enviar para validação: ${pendingFields.join(", ")}.`,
      )
      return
    }
    setError("")
    setSubmittingValidation(true)
    try {
      await onSubmitForValidation()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Não foi possível enviar o documento para validação.",
      )
    } finally {
      setSubmittingValidation(false)
    }
  }

  const handleExport = async (format: "DOCX" | "PDF") => {
    if (!onExport) return
    setError("")
    setExportingFormat(format)
    try {
      await onExport(format)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : `Não foi possível exportar o documento em ${format}.`,
      )
    } finally {
      setExportingFormat(null)
    }
  }

  return (
    <section className="panel form-panel" aria-label="Editor de documento">
      <div className="document-editor__topbar">
        <div>
          <button type="button" className="back-link" onClick={onBack}>
            ← Voltar para lista de documentos
          </button>
          <h2>{doc.title}</h2>
          <div className="extracted-field-card__badges">
            <Badge status={doc.status} />
            <span className="status-pill">Versão v{doc.versionNumber}</span>
            <small className="muted">
              Atualizado em {formatDate(doc.updatedAt)}
            </small>
          </div>
          {(onExport || (isEditable && onSubmitForValidation)) && (
            <div className="document-editor__actions">
              {isEditable && onSubmitForValidation && (
                <Button
                  icon="arrow"
                  disabled={submittingValidation}
                  onClick={handleSubmitValidation}
                >
                  {submittingValidation
                    ? "Enviando..."
                    : "Enviar para validação"}
                </Button>
              )}
              {onExport && (
                <>
                  <Button
                    variant="secondary"
                    disabled={exportingFormat !== null}
                    onClick={() => handleExport("DOCX")}
                  >
                    {exportingFormat === "DOCX"
                      ? "Exportando DOCX..."
                      : "Exportar DOCX"}
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={exportingFormat !== null}
                    onClick={() => handleExport("PDF")}
                  >
                    {exportingFormat === "PDF"
                      ? "Exportando PDF..."
                      : "Exportar PDF"}
                  </Button>
                </>
              )}
            </div>
          )}
        </div>
        <div
          className="filter-tabs"
          role="tablist"
          aria-label="Ferramentas do editor"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "editor"}
            className={activeTab === "editor" ? "active" : ""}
            onClick={() => setActiveTab("editor")}
          >
            Editor e seções
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "review"}
            className={activeTab === "review" ? "active" : ""}
            onClick={() => setActiveTab("review")}
          >
            Revisão automática
            {reviewData && reviewData.findings.length > 0
              ? ` (${reviewData.findings.length})`
              : ""}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "versions"}
            className={activeTab === "versions" ? "active" : ""}
            onClick={() => setActiveTab("versions")}
          >
            Versões ({versions.length || doc.versionNumber})
          </button>
        </div>
      </div>

      {!isEditable && (
        <div className="wizard-pending-banner" role="status">
          <Icon name="shield" size={18} />
          <span>
            Este documento está em status <strong>{doc.status}</strong> e
            encontra-se em modo somente leitura. Apenas rascunhos e documentos
            devolvidos podem ser editados ou restaurados.
          </span>
        </div>
      )}

      {error && (
        <div className="form-alert" role="alert">
          {error}
        </div>
      )}

      {activeTab === "editor" && (
        <div className="extracted-fields-list">
          <Field
            label="Título do documento"
            value={title}
            disabled={!isEditable}
            onChange={(event) => {
              setTitle(event.target.value)
              setError("")
            }}
          />

          {sectionKeys.length === 0 ? (
            <EmptyState
              icon="file"
              title="Documento sem seções estruturadas"
              description="Nenhuma seção editável foi encontrada nesta versão."
            />
          ) : (
            sectionKeys.map((key) => {
              const isRegenerating = regeneratingKey === key
              const isPromptOpen = regenPromptKey === key
              const field = fieldsByKey.get(key)
              const label = field?.label ?? humanizeSectionKey(key)
              const rawContent = sections[key] ?? ""
              const isPlaceholder = isFieldPlaceholderSection(rawContent)
              const evidences = field?.evidences ?? []
              const shownEvidence =
                openEvidence?.key === key ? openEvidence.evidence : null
              return (
                <article
                  key={key}
                  className={
                    field ? fieldCardClassName(field) : "extracted-field-card"
                  }
                  data-field-status={field?.status}
                >
                  <div className="extracted-field-card__header">
                    <div>
                      <strong>{label}</strong>
                      {field && (
                        <>
                          {" "}
                          <small className="muted">({field.format})</small>
                        </>
                      )}
                    </div>
                    {field && <FieldStatusPills field={field} />}
                    {isEditable && (
                      <Button
                        variant="secondary"
                        icon="spark"
                        disabled={Boolean(regeneratingKey)}
                        onClick={() => {
                          setRegenPromptKey(isPromptOpen ? null : key)
                          setRegenInstruction("")
                        }}
                      >
                        {isRegenerating ? "Regenerando..." : "Regenerar seção"}
                      </Button>
                    )}
                  </div>

                  {isPromptOpen && isEditable && (
                    <div className="document-regen-box">
                      <Field
                        label={`Instrução opcional para regenerar "${label}"`}
                        optional
                        placeholder="Ex.: Deixe o texto mais objetivo e destaque os prazos."
                        value={regenInstruction}
                        onChange={(event) =>
                          setRegenInstruction(event.target.value)
                        }
                      />
                      <div className="form-actions">
                        <Button
                          variant="secondary"
                          disabled={isRegenerating}
                          onClick={() => setRegenPromptKey(null)}
                        >
                          Cancelar
                        </Button>
                        <Button
                          icon="spark"
                          disabled={isRegenerating}
                          onClick={() => handleConfirmRegenerate(key)}
                        >
                          {isRegenerating
                            ? "Regenerando..."
                            : "Confirmar regeneração"}
                        </Button>
                      </div>
                    </div>
                  )}

                  {field?.ambiguityNote && (
                    <small className="field__error">
                      {field.ambiguityNote}
                    </small>
                  )}
                  {!field?.ambiguityNote &&
                    field?.status === "Pendente" &&
                    field.missingNote && (
                      <small className="muted">{field.missingNote}</small>
                    )}

                  <textarea
                    className="input textarea"
                    aria-label={`Conteúdo da seção ${label}`}
                    rows={field?.format === "Data" ? 2 : 4}
                    readOnly={!isEditable}
                    placeholder={
                      field ? fieldValuePlaceholder(field) : undefined
                    }
                    value={isPlaceholder ? "" : rawContent}
                    onChange={(event) => {
                      const nextValue = event.target.value
                      setSections((current) => ({
                        ...current,
                        [key]: nextValue,
                      }))
                      setError("")
                    }}
                  />

                  {field && (
                    <div className="extracted-field-card__footer">
                      {evidences.length > 0 ? (
                        <div className="extracted-field-card__badges">
                          {evidences.map((ev, index) => (
                            <button
                              key={`${ev.segmentId}-${index}`}
                              type="button"
                              className="transcript-segment__timestamp"
                              aria-expanded={shownEvidence === ev}
                              onClick={() =>
                                setOpenEvidence(
                                  shownEvidence === ev
                                    ? null
                                    : { key, evidence: ev },
                                )
                              }
                            >
                              <Icon name="play" size={13} />
                              <span>
                                Ver evidência ({ev.startTime} · {ev.speaker})
                              </span>
                            </button>
                          ))}
                        </div>
                      ) : (
                        <small className="muted">
                          {field.status === "Preenchido"
                            ? "Preenchido manualmente"
                            : "Sem evidência automática nas transcrições selecionadas"}
                        </small>
                      )}
                    </div>
                  )}
                  {shownEvidence && (
                    <blockquote className="evidence-quote">
                      &ldquo;{shownEvidence.excerpt}&rdquo;
                    </blockquote>
                  )}
                </article>
              )
            })
          )}

          {isEditable && (
            <>
              <Field
                label="Nota da alteração"
                optional
                placeholder="Ex.: Ajustados encaminhamentos e datas da reunião."
                value={changeNote}
                onChange={(event) => setChangeNote(event.target.value)}
              />
              <div className="form-actions">
                <Button icon="check" disabled={saving} onClick={handleSave}>
                  {saving ? "Salvando nova versão..." : "Salvar alterações"}
                </Button>
              </div>
            </>
          )}
        </div>
      )}

      {activeTab === "review" && (
        <div className="extracted-fields-list">
          <div className="extracted-field-card__header">
            <div>
              <h3>Revisão automática de qualidade</h3>
              <p className="muted">
                Verifica inconsistências, ortografia e aderência ao modelo com
                sugestões aplicáveis em um clique.
              </p>
            </div>
            <Button icon="spark" disabled={reviewing} onClick={handleRunReview}>
              {reviewing
                ? "Analisando documento..."
                : "Executar revisão automática"}
            </Button>
          </div>

          {!reviewData ? (
            <EmptyState
              icon="spark"
              title="Nenhuma revisão executada nesta sessão"
              description="Clique em Executar revisão automática para receber sugestões de melhoria."
            />
          ) : (
            <>
              <div className="wizard-pending-banner" role="status">
                <Icon name="spark" size={18} />
                <span>
                  <strong>
                    Resumo da revisão (v{reviewData.versionNumber})
                  </strong>
                  <small style={{ display: "block" }}>
                    {reviewData.summary}
                  </small>
                </span>
              </div>

              {reviewData.findings.length === 0 ? (
                <EmptyState
                  icon="check"
                  title="Nenhuma inconsistência encontrada"
                  description="O documento está aderente ao modelo e pronto para validação."
                />
              ) : (
                reviewData.findings.map((finding, index) => {
                  const isApplied = appliedFindingIndices.includes(index)
                  const isApplying = applyingIndex === index
                  return (
                    <article
                      key={`${finding.location}-${index}`}
                      className={`extracted-field-card ${
                        isApplied ? "" : "extracted-field-card--attention"
                      }`.trim()}
                    >
                      <div className="extracted-field-card__header">
                        <strong>{humanizeSectionKey(finding.location)}</strong>
                        <div className="extracted-field-card__badges">
                          <span className="status-pill">
                            {CATEGORY_LABELS[finding.category]}
                          </span>
                          <span
                            className={`status-pill ${
                              finding.severity === "HIGH"
                                ? "status-pill--warn"
                                : ""
                            }`.trim()}
                          >
                            Severidade: {SEVERITY_LABELS[finding.severity]}
                          </span>
                          {isApplied && (
                            <span className="status-pill status-pill--ok">
                              Aplicada
                            </span>
                          )}
                        </div>
                      </div>

                      <p>{finding.issue}</p>

                      {finding.evidence && (
                        <blockquote className="evidence-quote">
                          Trecho analisado: &ldquo;{finding.evidence}&rdquo;
                        </blockquote>
                      )}

                      <div className="document-suggestion-box">
                        <small className="muted">Sugestão recomendada:</small>
                        <p>{finding.suggestion}</p>
                      </div>

                      {isEditable && (
                        <div className="extracted-field-card__footer">
                          <Button
                            variant="secondary"
                            icon="check"
                            disabled={isApplied || isApplying}
                            onClick={() => handleApplyFinding(finding, index)}
                          >
                            {isApplied
                              ? "Sugestão aplicada"
                              : isApplying
                                ? "Aplicando..."
                                : "Aplicar sugestão"}
                          </Button>
                        </div>
                      )}
                    </article>
                  )
                })
              )}
            </>
          )}
        </div>
      )}

      {activeTab === "versions" && (
        <div className="extracted-fields-list">
          <div className="document-diff-controls">
            <label className="template-version-select">
              <span>Comparar de:</span>
              <select
                aria-label="Versão de origem para comparação"
                className="input"
                value={fromVersion}
                onChange={(event) => setFromVersion(Number(event.target.value))}
              >
                {versions.map((ver) => (
                  <option key={ver.versionNumber} value={ver.versionNumber}>
                    v{ver.versionNumber}
                  </option>
                ))}
              </select>
            </label>
            <label className="template-version-select">
              <span>até:</span>
              <select
                aria-label="Versão de destino para comparação"
                className="input"
                value={toVersion}
                onChange={(event) => setToVersion(Number(event.target.value))}
              >
                {versions.map((ver) => (
                  <option key={ver.versionNumber} value={ver.versionNumber}>
                    v{ver.versionNumber}
                  </option>
                ))}
              </select>
            </label>
            <Button
              variant="secondary"
              disabled={comparing || versions.length < 2}
              onClick={handleCompare}
            >
              {comparing ? "Comparando..." : "Comparar versões"}
            </Button>
          </div>

          {diffData && (
            <section
              className="extracted-field-card"
              aria-label="Comparação entre versões"
            >
              <div className="extracted-field-card__header">
                <strong>
                  Diferenças entre v{diffData.fromVersionNumber} e v
                  {diffData.toVersionNumber}
                </strong>
                <button
                  type="button"
                  className="text-link"
                  onClick={() => setDiffData(null)}
                >
                  Fechar comparação
                </button>
              </div>
              {diffData.titleChanged && (
                <div className="document-diff-grid">
                  <div>
                    <small className="muted">
                      Título (v{diffData.fromVersionNumber})
                    </small>
                    <p>{diffData.titleBefore}</p>
                  </div>
                  <div>
                    <small className="muted">
                      Título (v{diffData.toVersionNumber})
                    </small>
                    <p>{diffData.titleAfter}</p>
                  </div>
                </div>
              )}
              {diffData.changedSections.length === 0 &&
              !diffData.titleChanged ? (
                <p className="muted">
                  Nenhuma diferença de conteúdo entre as versões comparadas.
                </p>
              ) : (
                diffData.changedSections.map((entry) => (
                  <div key={entry.key} className="document-diff-section">
                    <strong>{humanizeSectionKey(entry.key)}</strong>
                    <div className="document-diff-grid">
                      <div>
                        <small className="muted">
                          Antes (v{diffData.fromVersionNumber})
                        </small>
                        <pre className="document-diff-pre">
                          {entry.before ?? "(seção ausente)"}
                        </pre>
                      </div>
                      <div>
                        <small className="muted">
                          Depois (v{diffData.toVersionNumber})
                        </small>
                        <pre className="document-diff-pre">
                          {entry.after ?? "(seção removida)"}
                        </pre>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </section>
          )}

          {versionsLoading ? (
            <p className="muted">Carregando histórico de versões...</p>
          ) : versions.length === 0 ? (
            <EmptyState
              icon="file"
              title="Nenhuma versão registrada"
              description="As versões do documento aparecerão aqui conforme forem criadas."
            />
          ) : (
            versions.map((ver) => {
              const isCurrent = ver.versionNumber === doc.versionNumber
              const isRestoring = restoringVersion === ver.versionNumber
              return (
                <article
                  key={ver.versionNumber}
                  className="extracted-field-card"
                >
                  <div className="extracted-field-card__header">
                    <div>
                      <strong>
                        Versão v{ver.versionNumber} · {ver.title}
                      </strong>
                      <small className="muted" style={{ display: "block" }}>
                        {CHANGE_TYPE_LABELS[ver.changeType] ?? ver.changeType} ·{" "}
                        {formatDate(ver.createdAt)}
                        {ver.restoredFromVersionNumber
                          ? ` · Restaurada da v${ver.restoredFromVersionNumber}`
                          : ""}
                      </small>
                    </div>
                    <div className="extracted-field-card__badges">
                      <Badge status={ver.status} />
                      {isCurrent && (
                        <span className="status-pill status-pill--ok">
                          Versão atual
                        </span>
                      )}
                    </div>
                  </div>
                  {ver.changeNote && (
                    <small className="muted">Nota: {ver.changeNote}</small>
                  )}
                  {!isCurrent && isEditable && (
                    <div className="extracted-field-card__footer">
                      <Button
                        variant="secondary"
                        disabled={restoringVersion !== null}
                        onClick={() => handleRestore(ver.versionNumber)}
                      >
                        {isRestoring
                          ? "Restaurando..."
                          : `Restaurar v${ver.versionNumber}`}
                      </Button>
                    </div>
                  )}
                </article>
              )
            })
          )}
        </div>
      )}
    </section>
  )
}
