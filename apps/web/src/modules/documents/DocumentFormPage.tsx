import { useEffect, useRef, useState } from "react"
import { Icon } from "@/components/Icon"
import {
  Button,
  EmptyState,
  Field,
  PageHeader,
  TextArea,
} from "@/components/ui"
import type { JobResponse } from "@/lib/api-schema.gen"
import type {
  DocumentItem,
  DocumentStatus,
  ExtractedField,
  FieldEvidence,
  Page,
  Template,
  TranscriptItem,
  User,
} from "@/lib/types"
import {
  generateDocumentFields,
  renderDocumentFromFields,
  serializeFieldValueForApi,
} from "./document-generation"
import {
  NOTIFICATION_FAILED_WARNING,
  describeDocumentApiError,
  isSavedButNotificationFailed,
} from "./documents-api"
import {
  FieldStatusPills,
  fieldCardClassName,
  fieldNeedsAttention,
  fieldValuePlaceholder,
} from "./FieldStatusPills"

type WizardStep = 1 | 2 | 3 | 4

export interface LoadedApiGeneratedDocument {
  documentId: string
  versionNumber: number
  title: string
  fields: ExtractedField[]
}

export interface StartGenerationInput {
  templateId: string
  transcriptIds: string[]
  extraContext: string
}

export interface DocumentWizardApiHandlers {
  startGeneration: (input: StartGenerationInput) => Promise<JobResponse>
  pollJob: (jobId: string) => Promise<JobResponse>
  cancelJob: (jobId: string) => Promise<JobResponse>
  loadGeneratedDocument: (
    documentId: string,
    template: Template,
  ) => Promise<LoadedApiGeneratedDocument>
  completeField: (
    documentId: string,
    fieldKey: string,
    expectedVersionNumber: number,
    value: string | string[],
    template: Template,
  ) => Promise<LoadedApiGeneratedDocument>
  updateTitle: (
    documentId: string,
    expectedVersionNumber: number,
    title: string,
  ) => Promise<number>
  submitForValidation: (
    documentId: string,
    expectedVersionNumber: number,
  ) => Promise<void>
  onCompletedNavigation: (status: DocumentStatus, warning?: string) => void
  pollIntervalMs?: number
}

export interface DocumentFormPageProps {
  templates: Template[]
  transcripts?: TranscriptItem[]
  transcriptsLoading?: boolean
  transcriptsError?: string
  user: User
  save: (doc: DocumentItem) => void
  onNavigate?: (page: Page) => void
  onOpenTranscript?: (transcriptId: string) => void
  apiHandlers?: DocumentWizardApiHandlers
}

function normalizeDocumentType(category: string): DocumentItem["type"] {
  if (category === "Ofício") return "Ofício"
  if (category === "Prestação de contas") return "Prestação de contas"
  return "Ata"
}

export function DocumentFormPage({
  templates,
  transcripts = [],
  transcriptsLoading = false,
  transcriptsError,
  user,
  save,
  onNavigate,
  onOpenTranscript,
  apiHandlers,
}: DocumentFormPageProps) {
  const isApiMode = Boolean(apiHandlers)
  const [step, setStep] = useState<WizardStep>(1)
  const [selectedTemplateId, setSelectedTemplateId] = useState(
    templates[0]?.id ?? "",
  )
  const [selectedTranscriptIds, setSelectedTranscriptIds] = useState<string[]>(
    transcripts[0] ? [transcripts[0].id] : [],
  )
  const [title, setTitle] = useState("")
  const [persistedTitle, setPersistedTitle] = useState("")
  const [extraContext, setExtraContext] = useState("")
  const [extractedFields, setExtractedFields] = useState<ExtractedField[]>([])
  // Valores como estão no servidor: o que difere deles foi digitado e ainda não salvo.
  const savedFieldValuesRef = useRef<Record<string, string>>({})
  const [activeEvidence, setActiveEvidence] = useState<FieldEvidence | null>(
    null,
  )
  const [error, setError] = useState("")

  // Estado específico da geração assíncrona via API
  const [activeJob, setActiveJob] = useState<JobResponse | null>(null)
  const [generatedDocumentId, setGeneratedDocumentId] = useState<string | null>(
    null,
  )
  const [documentVersionNumber, setDocumentVersionNumber] = useState(1)
  const [savingFieldKey, setSavingFieldKey] = useState<string | null>(null)
  const [submittingAction, setSubmittingAction] =
    useState<"draft" | "validation" | null>(null)
  const pollTimerRef = useRef<number | null>(null)

  const selectedTemplate =
    templates.find((tpl) => tpl.id === selectedTemplateId) ?? templates[0]

  useEffect(() => {
    if (!selectedTemplateId && templates[0]) {
      setSelectedTemplateId(templates[0].id)
    }
  }, [selectedTemplateId, templates])

  useEffect(() => {
    if (selectedTranscriptIds.length === 0 && transcripts[0]) {
      setSelectedTranscriptIds([transcripts[0].id])
    }
  }, [selectedTranscriptIds.length, transcripts])

  useEffect(() => {
    return () => {
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current)
      }
    }
  }, [])

  const toggleTranscript = (transcriptId: string) => {
    setSelectedTranscriptIds((current) =>
      current.includes(transcriptId)
        ? current.filter((id) => id !== transcriptId)
        : [...current, transcriptId],
    )
    setError("")
  }

  const clearPollTimer = () => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current)
      pollTimerRef.current = null
    }
  }

  const applyLoadedApiDocument = (loaded: LoadedApiGeneratedDocument) => {
    setGeneratedDocumentId(loaded.documentId)
    setDocumentVersionNumber(loaded.versionNumber)
    setTitle(loaded.title)
    setPersistedTitle(loaded.title)
    setExtractedFields(loaded.fields)
    savedFieldValuesRef.current = Object.fromEntries(
      loaded.fields.map((field) => [field.key, field.value]),
    )
    const firstEvidence =
      loaded.fields.find((field) => field.evidence)?.evidence ?? null
    setActiveEvidence(firstEvidence)
  }

  const pollUntilDone = async (
    jobId: string,
    template: Template,
    handlers: DocumentWizardApiHandlers,
  ) => {
    try {
      const latest = await handlers.pollJob(jobId)
      setActiveJob(latest)

      if (latest.state === "COMPLETED") {
        clearPollTimer()
        const loaded = await handlers.loadGeneratedDocument(
          latest.resource_id,
          template,
        )
        applyLoadedApiDocument(loaded)
        setActiveJob(null)
        setStep(4)
        return
      }

      if (latest.state === "FAILED" || latest.state === "CANCELED") {
        clearPollTimer()
        setActiveJob(null)
        setError(
          latest.state === "CANCELED"
            ? "A geração do documento foi cancelada."
            : latest.error || "Falha ao gerar o documento com IA.",
        )
        return
      }

      const intervalMs = handlers.pollIntervalMs ?? 1500
      pollTimerRef.current = window.setTimeout(() => {
        void pollUntilDone(jobId, template, handlers)
      }, intervalMs)
    } catch (pollError) {
      clearPollTimer()
      setActiveJob(null)
      setError(describeDocumentApiError(pollError))
    }
  }

  const handleGenerate = async () => {
    if (!selectedTemplate) {
      setError("Selecione um modelo ativo para gerar o documento.")
      return
    }
    if (isApiMode && selectedTranscriptIds.length === 0) {
      setError("Selecione pelo menos uma transcrição para gerar o documento.")
      return
    }
    setError("")

    if (apiHandlers) {
      try {
        const job = await apiHandlers.startGeneration({
          templateId: selectedTemplate.id,
          transcriptIds: selectedTranscriptIds,
          extraContext,
        })
        setActiveJob(job)
        if (job.state === "COMPLETED") {
          const loaded = await apiHandlers.loadGeneratedDocument(
            job.resource_id,
            selectedTemplate,
          )
          applyLoadedApiDocument(loaded)
          setActiveJob(null)
          setStep(4)
          return
        }
        const intervalMs = apiHandlers.pollIntervalMs ?? 1500
        pollTimerRef.current = window.setTimeout(() => {
          void pollUntilDone(job.id, selectedTemplate, apiHandlers)
        }, intervalMs)
      } catch (requestError) {
        setActiveJob(null)
        setError(describeDocumentApiError(requestError))
      }
      return
    }

    const chosenTranscripts = transcripts.filter((tr) =>
      selectedTranscriptIds.includes(tr.id),
    )
    const generated = generateDocumentFields(
      selectedTemplate,
      chosenTranscripts,
      extraContext,
    )
    setExtractedFields(generated)
    const firstEvidence =
      generated.find((field) => field.evidence)?.evidence ?? null
    setActiveEvidence(firstEvidence)
    if (!title.trim()) {
      const sourceTitle = chosenTranscripts[0]?.title
      setTitle(
        sourceTitle
          ? `${selectedTemplate.name} — ${sourceTitle}`
          : `${selectedTemplate.name} — Rascunho`,
      )
    }
    setStep(4)
  }

  const handleCancelGeneration = async () => {
    if (!apiHandlers || !activeJob) return
    clearPollTimer()
    try {
      await apiHandlers.cancelJob(activeJob.id)
      setActiveJob(null)
      setError("A geração do documento foi cancelada.")
    } catch (cancelError) {
      setError(describeDocumentApiError(cancelError))
    }
  }

  const updateFieldValue = (key: string, nextValue: string) => {
    setExtractedFields((current) =>
      current.map((field) => {
        if (field.key !== key) return field
        if (isApiMode) {
          // Em modo API, o status oficial passa para Preenchido após salvar no backend.
          return { ...field, value: nextValue }
        }
        const trimmed = nextValue.trim()
        return {
          ...field,
          value: nextValue,
          status: trimmed ? "Preenchido" : "Pendente",
          ambiguityNote: trimmed ? undefined : field.ambiguityNote,
        }
      }),
    )
    setError("")
  }

  const handleConfirmOrCompleteField = async (field: ExtractedField) => {
    if (!field.value.trim()) {
      setError(
        `Informe um valor para o campo "${field.label}" antes de salvar.`,
      )
      return
    }
    setError("")

    if (apiHandlers && generatedDocumentId && selectedTemplate) {
      setSavingFieldKey(field.key)
      try {
        const serialized = serializeFieldValueForApi(field, field.value)
        const updated = await apiHandlers.completeField(
          generatedDocumentId,
          field.key,
          documentVersionNumber,
          serialized,
          selectedTemplate,
        )
        applyLoadedApiDocument(updated)
      } catch (completeError) {
        setError(describeDocumentApiError(completeError))
      } finally {
        setSavingFieldKey(null)
      }
      return
    }

    setExtractedFields((current) =>
      current.map((item) =>
        item.key === field.key
          ? { ...item, status: "Preenchido", ambiguityNote: undefined }
          : item,
      ),
    )
  }

  const pendingOrAmbiguousCount =
    extractedFields.filter(fieldNeedsAttention).length

  const hasUnsavedValue = (field: ExtractedField) =>
    isApiMode &&
    fieldNeedsAttention(field) &&
    field.value.trim() !== "" &&
    field.value !== (savedFieldValuesRef.current[field.key] ?? "")

  const blockingRequiredFields = extractedFields.filter(
    (field) =>
      field.required &&
      ((fieldNeedsAttention(field) && !hasUnsavedValue(field)) ||
        !field.value.trim()),
  )

  /**
   * Grava os valores digitados em campos pendentes/ambíguos que o usuário não
   * salvou um a um: sem isso, "Salvar rascunho" descartava o que foi preenchido.
   */
  const persistUnsavedFields = async (
    handlers: DocumentWizardApiHandlers,
    documentId: string,
    template: Template,
    startVersion: number,
  ): Promise<number> => {
    const unsaved = extractedFields.filter(hasUnsavedValue)
    let version = startVersion
    let latest: LoadedApiGeneratedDocument | null = null
    const savedKeys = new Set<string>()
    try {
      for (const field of unsaved) {
        try {
          latest = await handlers.completeField(
            documentId,
            field.key,
            version,
            serializeFieldValueForApi(field, field.value),
            template,
          )
        } catch (fieldError) {
          throw new Error(
            `${field.label}: ${describeDocumentApiError(fieldError)}`,
          )
        }
        version = latest.versionNumber
        savedKeys.add(field.key)
      }
    } finally {
      if (latest) {
        const typedValues = new Map(
          unsaved
            .filter((field) => !savedKeys.has(field.key))
            .map((field) => [field.key, field.value]),
        )
        const loaded = latest
        applyLoadedApiDocument(loaded)
        if (typedValues.size > 0) {
          setExtractedFields(
            loaded.fields.map((field) =>
              typedValues.has(field.key)
                ? { ...field, value: typedValues.get(field.key) ?? field.value }
                : field,
            ),
          )
        }
      }
    }
    return version
  }

  const handleSaveDocument = async (status: DocumentStatus) => {
    if (!selectedTemplate) return
    if (!title.trim()) {
      setError("Informe o título do documento antes de salvar.")
      return
    }
    if (status === "Em validação" && blockingRequiredFields.length > 0) {
      const names = blockingRequiredFields.map((item) => item.label).join(", ")
      setError(
        `Complete ou confirme os campos obrigatórios pendentes antes de enviar para validação: ${names}.`,
      )
      return
    }
    setError("")

    if (apiHandlers && generatedDocumentId) {
      setSubmittingAction(status === "Em validação" ? "validation" : "draft")
      try {
        let currentVersion = documentVersionNumber
        const trimmedTitle = title.trim()
        if (trimmedTitle !== persistedTitle) {
          currentVersion = await apiHandlers.updateTitle(
            generatedDocumentId,
            currentVersion,
            trimmedTitle,
          )
          setDocumentVersionNumber(currentVersion)
          setPersistedTitle(trimmedTitle)
        }
        try {
          currentVersion = await persistUnsavedFields(
            apiHandlers,
            generatedDocumentId,
            selectedTemplate,
            currentVersion,
          )
        } catch (fieldError) {
          // Os campos já gravados foram aplicados; mantém os demais valores digitados.
          setError(
            fieldError instanceof Error
              ? fieldError.message
              : describeDocumentApiError(fieldError),
          )
          return
        }
        if (status === "Em validação") {
          await apiHandlers.submitForValidation(
            generatedDocumentId,
            currentVersion,
          )
        }
        apiHandlers.onCompletedNavigation(status)
      } catch (submitError) {
        if (
          status === "Em validação" &&
          isSavedButNotificationFailed(submitError)
        ) {
          // O envio foi gravado; só a notificação falhou.
          apiHandlers.onCompletedNavigation(status, NOTIFICATION_FAILED_WARNING)
          return
        }
        setError(describeDocumentApiError(submitError))
        // Ressincroniza a versão: sem isso, toda nova tentativa recebe 409.
        try {
          applyLoadedApiDocument(
            await apiHandlers.loadGeneratedDocument(
              generatedDocumentId,
              selectedTemplate,
            ),
          )
        } catch {
          // Mantém o erro original visível.
        }
      } finally {
        setSubmittingAction(null)
      }
      return
    }

    const content = renderDocumentFromFields(
      selectedTemplate,
      title.trim(),
      extractedFields,
      extraContext,
    )

    save({
      id: crypto.randomUUID(),
      institutionId: user.institutionId,
      title: title.trim(),
      type: normalizeDocumentType(selectedTemplate.type),
      content,
      status,
      authorId: user.id,
      updatedAt: new Date().toISOString(),
      templateId: selectedTemplate.id,
      templateVersion: selectedTemplate.currentVersion ?? 1,
      sourceTranscriptIds: selectedTranscriptIds,
      extractedFields,
    })
  }

  return (
    <>
      <PageHeader
        eyebrow="ASSISTENTE DE GERAÇÃO"
        title="Gerar documento"
        description="Escolha o modelo, selecione as transcrições de origem, informe dados complementares e revise os campos extraídos com evidências."
      />

      <ol className="wizard-steps" aria-label="Etapas do assistente">
        {([
          { id: 1, label: "1. Modelo" },
          { id: 2, label: "2. Transcrições" },
          { id: 3, label: "3. Informações extras" },
          { id: 4, label: "4. Revisão de campos" },
        ] as const).map((item) => (
          <li
            key={item.id}
            className={`wizard-step ${
              step === item.id
                ? "wizard-step--active"
                : step > item.id
                  ? "wizard-step--done"
                  : ""
            }`.trim()}
            aria-current={step === item.id ? "step" : undefined}
          >
            <span>{item.label}</span>
          </li>
        ))}
      </ol>

      {error && (
        <div
          className="form-alert"
          role="alert"
          style={{ marginBottom: "16px" }}
        >
          {error}
        </div>
      )}

      {step === 1 && (
        <section className="panel form-panel">
          <h2>Passo 1: Escolha o modelo de documento</h2>
          <p className="muted">
            Os campos e regras da versão atual do modelo serão utilizados na
            extração.
          </p>
          {templates.length === 0 ? (
            <EmptyState
              icon="layers"
              title="Nenhum modelo ativo disponível"
              description="Ative ou crie um modelo na Biblioteca de Modelos para gerar documentos."
            />
          ) : (
            <div className="wizard-choice-grid">
              {templates.map((tpl) => {
                const isSelected = tpl.id === selectedTemplate?.id
                const fieldsCount =
                  tpl.versions?.[tpl.versions.length - 1]?.fields.length
                return (
                  <label
                    key={tpl.id}
                    className={`compression-profile-card ${
                      isSelected ? "compression-profile-card--active" : ""
                    }`.trim()}
                  >
                    <input
                      type="radio"
                      name="wizard-template"
                      value={tpl.id}
                      checked={isSelected}
                      onChange={() => {
                        setSelectedTemplateId(tpl.id)
                        setError("")
                      }}
                    />
                    <div>
                      <strong>
                        {tpl.name} · v{tpl.currentVersion ?? 1}
                      </strong>
                      <small className="muted">
                        {tpl.type}
                        {typeof fieldsCount === "number"
                          ? ` · ${fieldsCount} campos`
                          : ""}
                      </small>
                      <small>{tpl.description}</small>
                    </div>
                  </label>
                )
              })}
            </div>
          )}
          <div className="form-actions">
            <Button
              icon="arrow"
              disabled={!selectedTemplate}
              onClick={() => setStep(2)}
            >
              Continuar para transcrições
            </Button>
          </div>
        </section>
      )}

      {step === 2 && (
        <section className="panel form-panel">
          <h2>Passo 2: Selecione uma ou mais transcrições</h2>
          <p className="muted">
            A IA extrairá participantes, pauta, decisões e encaminhamentos a
            partir das transcrições escolhidas, mantendo o vínculo com os
            trechos originais.
          </p>
          {transcriptsError && (
            <div className="form-alert" role="alert">
              {transcriptsError}
            </div>
          )}
          {transcriptsLoading ? (
            <p className="muted">Carregando transcrições disponíveis...</p>
          ) : transcripts.length === 0 ? (
            <EmptyState
              icon="mic"
              title="Nenhuma transcrição disponível"
              description={
                isApiMode
                  ? "Transcreva ao menos uma mídia em Transcrições antes de gerar um documento com IA."
                  : "Você ainda pode avançar e preencher as informações manualmente ou solicitar uma transcrição primeiro."
              }
            />
          ) : (
            <div className="wizard-choice-grid">
              {transcripts.map((tr) => {
                const checked = selectedTranscriptIds.includes(tr.id)
                const segmentsTotal = tr.segmentsCount ?? tr.segments.length
                return (
                  <label
                    key={tr.id}
                    className={`compression-profile-card ${
                      checked ? "compression-profile-card--active" : ""
                    }`.trim()}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleTranscript(tr.id)}
                    />
                    <div>
                      <strong>{tr.title}</strong>
                      <small className="muted">
                        {tr.language} · {tr.speakersCount} falantes ·{" "}
                        {segmentsTotal} trechos
                      </small>
                    </div>
                  </label>
                )
              })}
            </div>
          )}
          <div className="form-actions">
            <Button variant="secondary" onClick={() => setStep(1)}>
              Voltar
            </Button>
            <Button
              icon="arrow"
              disabled={isApiMode && selectedTranscriptIds.length === 0}
              onClick={() => setStep(3)}
            >
              Continuar para informações extras
            </Button>
          </div>
        </section>
      )}

      {step === 3 && (
        <section className="panel form-panel">
          <h2>Passo 3: Informações adicionais</h2>
          <p className="muted">
            Inclua dados que não constam na gravação (como data oficial, número
            de protocolo ou observações complementares).
          </p>
          {!isApiMode && (
            <Field
              label="Título do documento"
              optional
              placeholder="Ex.: Ata da Reunião Pedagógica — Maio/2026"
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          )}
          <TextArea
            label="Informações extras para a geração"
            value={extraContext}
            onChange={(event) => setExtraContext(event.target.value)}
            placeholder="Ex.: Data oficial da reunião: 22/05/2026. Local: Sala de reuniões da diretoria."
          />

          {activeJob && (
            <div className="wizard-pending-banner" role="status">
              <Icon name="spark" size={18} />
              <div style={{ flex: 1 }}>
                <strong>
                  {activeJob.state === "QUEUED"
                    ? "Solicitação na fila de processamento..."
                    : "Gerando documento com IA..."}
                </strong>
                <small style={{ display: "block", marginTop: "4px" }}>
                  Progresso atual: {activeJob.progress_percent}%
                </small>
                <progress
                  max={100}
                  value={activeJob.progress_percent}
                  style={{ width: "100%", marginTop: "8px" }}
                />
              </div>
              <Button variant="secondary" onClick={handleCancelGeneration}>
                Cancelar geração
              </Button>
            </div>
          )}

          <div className="form-actions">
            <Button
              variant="secondary"
              disabled={Boolean(activeJob)}
              onClick={() => setStep(2)}
            >
              Voltar
            </Button>
            <Button
              icon="spark"
              disabled={Boolean(activeJob)}
              onClick={handleGenerate}
            >
              {activeJob ? "Gerando documento..." : "Gerar documento com IA"}
            </Button>
          </div>
        </section>
      )}

      {step === 4 && (
        <div className="wizard-review-layout">
          <section className="panel form-panel">
            <div className="panel__header" style={{ padding: 0, border: 0 }}>
              <div>
                <h2>Passo 4: Revisão de campos e evidências</h2>
                <p>
                  Revise os valores extraídos, verifique as evidências na
                  transcrição e complete os campos pendentes ou ambíguos.
                </p>
              </div>
            </div>

            <Field
              label="Título do documento"
              value={title}
              onChange={(event) => {
                setTitle(event.target.value)
                setError("")
              }}
            />

            {pendingOrAmbiguousCount > 0 && (
              <div className="wizard-pending-banner" role="status">
                <Icon name="shield" size={18} />
                <span>
                  <strong>
                    {pendingOrAmbiguousCount}{" "}
                    {pendingOrAmbiguousCount === 1
                      ? "campo requer atenção"
                      : "campos requerem atenção"}
                  </strong>
                  <small style={{ display: "block" }}>
                    Campos sem evidência ficam como Pendente e campos de baixa
                    confiança ou conflito como Ambíguo. Complete-os abaixo antes
                    de enviar para validação.
                  </small>
                </span>
              </div>
            )}

            <div className="extracted-fields-list">
              {extractedFields.map((field) => {
                const needsAttention = fieldNeedsAttention(field)
                const evidences =
                  field.evidences && field.evidences.length > 0
                    ? field.evidences
                    : field.evidence
                      ? [field.evidence]
                      : []
                const isSavingField = savingFieldKey === field.key
                const placeholder = fieldValuePlaceholder(field)

                return (
                  <article
                    key={field.key}
                    className={fieldCardClassName(field)}
                    data-field-status={field.status}
                  >
                    <div className="extracted-field-card__header">
                      <div>
                        <strong>{field.label}</strong>{" "}
                        <small className="muted">({field.format})</small>
                      </div>
                      <FieldStatusPills field={field} />
                    </div>

                    {field.ambiguityNote && (
                      <small className="field__error">
                        {field.ambiguityNote}
                      </small>
                    )}

                    {!field.ambiguityNote &&
                      field.status === "Pendente" &&
                      field.missingNote && (
                        <small className="muted">{field.missingNote}</small>
                      )}

                    <textarea
                      className="input textarea"
                      aria-label={`Valor do campo ${field.label}`}
                      rows={field.format === "Lista" ? 3 : 2}
                      placeholder={placeholder}
                      value={field.value}
                      readOnly={isApiMode && !needsAttention}
                      onChange={(event) =>
                        updateFieldValue(field.key, event.target.value)
                      }
                    />

                    <div className="extracted-field-card__footer">
                      {evidences.length > 0 ? (
                        <div className="extracted-field-card__badges">
                          {evidences.map((ev, index) => (
                            <button
                              key={`${ev.segmentId}-${index}`}
                              type="button"
                              className="transcript-segment__timestamp"
                              onClick={() => setActiveEvidence(ev)}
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
                          Sem evidência automática nas transcrições selecionadas
                        </small>
                      )}

                      {isApiMode && needsAttention && (
                        <Button
                          variant="secondary"
                          disabled={isSavingField || !field.value.trim()}
                          onClick={() => handleConfirmOrCompleteField(field)}
                        >
                          {isSavingField
                            ? "Salvando..."
                            : field.status === "Ambíguo"
                              ? "Confirmar valor"
                              : "Salvar campo"}
                        </Button>
                      )}

                      {!isApiMode &&
                        field.status === "Ambíguo" &&
                        field.value.trim() && (
                          <button
                            type="button"
                            className="text-link"
                            onClick={() => handleConfirmOrCompleteField(field)}
                          >
                            Confirmar valor
                          </button>
                        )}
                    </div>
                  </article>
                )
              })}
            </div>

            <div className="form-actions">
              <Button
                variant="secondary"
                disabled={submittingAction !== null}
                onClick={() => setStep(3)}
              >
                Voltar
              </Button>
              <Button
                variant="accent"
                icon="check"
                disabled={submittingAction !== null}
                onClick={() => handleSaveDocument("Rascunho")}
              >
                {submittingAction === "draft"
                  ? "Salvando..."
                  : "Salvar rascunho"}
              </Button>
              <Button
                icon="arrow"
                disabled={submittingAction !== null}
                onClick={() => handleSaveDocument("Em validação")}
              >
                {submittingAction === "validation"
                  ? "Enviando..."
                  : "Enviar para validação"}
              </Button>
            </div>
          </section>

          <aside
            className="panel evidence-panel"
            aria-label="Evidência da transcrição"
          >
            <div className="panel__header">
              <div>
                <h3>Evidência na transcrição</h3>
                <p>Rastreabilidade direta da fonte utilizada pela IA.</p>
              </div>
            </div>
            <div className="evidence-panel__body">
              {activeEvidence ? (
                <>
                  <span className="eyebrow">
                    {activeEvidence.transcriptTitle}
                  </span>
                  <strong>
                    {activeEvidence.speaker} ({activeEvidence.startTime} –{" "}
                    {activeEvidence.endTime})
                  </strong>
                  <blockquote className="evidence-quote">
                    &ldquo;{activeEvidence.excerpt}&rdquo;
                  </blockquote>
                  {(onOpenTranscript || onNavigate) && (
                    <Button
                      variant="secondary"
                      icon="mic"
                      onClick={() => {
                        if (onOpenTranscript && activeEvidence.transcriptId) {
                          onOpenTranscript(activeEvidence.transcriptId)
                          return
                        }
                        onNavigate?.("transcripts")
                      }}
                    >
                      Abrir em Transcrições
                    </Button>
                  )}
                </>
              ) : (
                <p className="muted">
                  Clique em &ldquo;Ver evidência&rdquo; em qualquer campo
                  extraído para visualizar o trecho correspondente da
                  transcrição.
                </p>
              )}
            </div>
          </aside>
        </div>
      )}
    </>
  )
}
