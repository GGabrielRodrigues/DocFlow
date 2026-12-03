import { useState } from "react"

import { Icon } from "@/components/Icon"

import { Button, Field, PageHeader, SelectField } from "@/components/ui"

import { ApiProblemError } from "@/lib/http-client"

import type { Institution } from "@/lib/types"

import { type InstitutionPrivacyConfig, PrivacyPanel } from "./PrivacyPanel"

import {
  describeApiError,
  type InstitutionQuotas,
  type InstitutionUsage,
  QUOTA_MAX,
  type QuotaUsage,
} from "./admin-api"

/** Políticas configuráveis pelo administrador (FE-20, RN-07 e RN-15). */

export interface InstitutionPolicies {
  aiProcessingEnabled: boolean

  allowAuthorSelfApproval: boolean

  setAiProcessingEnabled: (enabled: boolean) => Promise<unknown>

  setAllowAuthorSelfApproval: (allowed: boolean) => Promise<unknown>
}

export interface InstitutionPageProps {
  institution: Institution

  isAdmin: boolean

  save: (item: Institution) => void | Promise<unknown>

  policies?: InstitutionPolicies

  /** Com a API, CNPJ e tipo são imutáveis (BE-26). */

  lockedIdentity?: boolean

  loadError?: string

  /** Consumo e cotas da instituição (BE-20); só em modo API. */

  usage?: InstitutionUsage

  /** Cotas próprias (`null` = padrão); com `saveQuotas`, o administrador pode alterá-las. */

  quotas?: InstitutionQuotas

  saveQuotas?: (changes: Partial<InstitutionQuotas>) => Promise<unknown>

  /** Retenção de mídias e solicitações de titulares LGPD (FE-16). */

  privacy?: InstitutionPrivacyConfig
}

export function InstitutionPage({
  institution,

  isAdmin,

  save,

  policies,

  lockedIdentity = false,

  loadError,

  usage,

  quotas,

  saveQuotas,

  privacy,
}: InstitutionPageProps) {
  const [editing, setEditing] = useState(false)

  const [form, setForm] = useState(institution)

  const [saving, setSaving] = useState(false)

  const [formError, setFormError] = useState("")

  const submit = async () => {
    setFormError("")

    setSaving(true)

    try {
      await save(form)

      setEditing(false)
    } catch (error) {
      setFormError(describeApiError(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <PageHeader
        eyebrow="INSTITUIÇÃO"
        title="Dados institucionais"
        description="Informações do espaço de trabalho ativo."
        action={
          isAdmin && !editing ? (
            <Button
              variant="secondary"
              icon="edit"
              onClick={() => {
                setForm(institution)

                setFormError("")

                setEditing(true)
              }}
            >
              Editar dados
            </Button>
          ) : undefined
        }
      />
      <section className="panel institution-card">
        {loadError && (
          <div className="form-alert" role="alert">
            {loadError}
          </div>
        )}
        <div className="institution-card__heading">
          <span>
            <Icon name="building" size={28} />
          </span>
          <div>
            <h2>{institution.name}</h2>
            <p>{institution.type}</p>
          </div>
        </div>
        {editing ? (
          <form
            className="form-grid"
            onSubmit={(event) => {
              event.preventDefault()

              void submit()
            }}
          >
            {formError && (
              <div className="form-alert field--span" role="alert">
                {formError}
              </div>
            )}
            <div className="field--span">
              <Field
                label="Nome da instituição"
                value={form.name}
                onChange={(event) =>
                  setForm({ ...form, name: event.target.value })
                }
              />
            </div>
            <SelectField
              label="Tipo"
              value={form.type}
              disabled={lockedIdentity}
              onChange={(event) =>
                setForm({
                  ...form,

                  type: event.target.value as Institution["type"],
                })
              }
            >
              <option>Escola</option>
              <option>Outra instituição</option>
            </SelectField>
            <Field
              label="CNPJ"
              optional={!lockedIdentity}
              value={form.cnpj}
              disabled={lockedIdentity}
              hint={
                lockedIdentity
                  ? "CNPJ e tipo não podem ser alterados."
                  : undefined
              }
              onChange={(event) =>
                setForm({ ...form, cnpj: event.target.value })
              }
            />
            <Field
              label="E-mail institucional"
              type="email"
              value={form.email}
              onChange={(event) =>
                setForm({ ...form, email: event.target.value })
              }
            />
            <Field
              label="Telefone"
              optional
              value={form.phone}
              onChange={(event) =>
                setForm({ ...form, phone: event.target.value })
              }
            />
            <div className="field--span">
              <Field
                label="Endereço"
                optional
                value={form.address}
                onChange={(event) =>
                  setForm({ ...form, address: event.target.value })
                }
              />
            </div>
            <div className="form-actions field--span">
              <Button
                variant="secondary"
                onClick={() => {
                  setForm(institution)

                  setFormError("")

                  setEditing(false)
                }}
              >
                Cancelar
              </Button>
              <Button type="submit" disabled={saving}>
                {saving ? "Salvando..." : "Salvar alterações"}
              </Button>
            </div>
          </form>
        ) : (
          <dl className="details-grid">
            <div>
              <dt>CNPJ</dt>
              <dd>{institution.cnpj || "Não informado"}</dd>
            </div>
            <div>
              <dt>E-mail institucional</dt>
              <dd>{institution.email}</dd>
            </div>
            <div>
              <dt>Telefone</dt>
              <dd>{institution.phone || "Não informado"}</dd>
            </div>
            <div>
              <dt>Endereço</dt>
              <dd>{institution.address || "Não informado"}</dd>
            </div>
          </dl>
        )}
        {!isAdmin && (
          <div className="info-note">
            <Icon name="shield" size={18} />
            Somente administradores podem editar estes dados.
          </div>
        )}
      </section>
      {usage && (
        <UsagePanel
          usage={usage}
          quotas={quotas}
          saveQuotas={isAdmin ? saveQuotas : undefined}
        />
      )}
      {policies && <PoliciesPanel policies={policies} isAdmin={isAdmin} />}
      {privacy && <PrivacyPanel privacy={privacy} isAdmin={isAdmin} />}
    </>
  )
}

const numberFormat = new Intl.NumberFormat("pt-BR", {
  maximumFractionDigits: 1,
})

const GIB = 1024 ** 3

function formatQuota(value: number, unit: QuotaUsage["unit"]): string {
  if (unit === "minutes") return `${numberFormat.format(value)} min`

  if (unit === "tokens") return `${numberFormat.format(value)} tokens`

  return `${numberFormat.format(value / GIB)} GB`
}

function formatRenewal(periodEnd: string): string {
  return new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC" }).format(
    new Date(periodEnd),
  )
}

type QuotaKey = keyof InstitutionQuotas

interface UsageRow {
  key: QuotaKey

  label: string

  quota: QuotaUsage

  note: string
}

/** Como cada cota é editada: minutos e tokens inteiros; armazenamento em GB (GiB). */

interface QuotaInput {
  label: string

  defaultLabel: string

  unitLabel: string

  integer: boolean

  toInput: (value: number) => number

  fromInput: (value: number) => number
}

const QUOTA_INPUTS: Record<QuotaKey, QuotaInput> = {
  transcriptionMinutes: {
    label: "Cota de transcrição (minutos por mês)",

    defaultLabel: "Usar o padrão da plataforma para transcrição",

    unitLabel: "minutos",

    integer: true,

    toInput: (value) => value,

    fromInput: (value) => value,
  },

  llmTokens: {
    label: "Cota de tokens de IA (tokens por mês)",

    defaultLabel: "Usar o padrão da plataforma para tokens de IA",

    unitLabel: "tokens",

    integer: true,

    toInput: (value) => value,

    fromInput: (value) => value,
  },

  storageBytes: {
    label: "Cota de armazenamento (GB)",

    defaultLabel: "Usar o padrão da plataforma para armazenamento",

    unitLabel: "GB",

    integer: false,

    toInput: (value) => Math.round((value / GIB) * 100) / 100,

    fromInput: (value) => Math.round(value * GIB),
  },
}

const QUOTA_KEYS = Object.keys(QUOTA_INPUTS) as QuotaKey[]

/** Campos do `PATCH /institution` que a API aponta nos erros de validação. */

const QUOTA_API_FIELDS: Record<string, QuotaKey> = {
  quota_transcription_minutes: "transcriptionMinutes",

  quota_llm_tokens: "llmTokens",

  quota_storage_bytes: "storageBytes",
}

interface QuotaDraft {
  useDefault: boolean

  value: string
}

type QuotaForm = Record<QuotaKey, QuotaDraft>

type QuotaErrors = Partial<Record<QuotaKey, string>>

function initialQuotaForm(
  rows: UsageRow[],

  quotas: InstitutionQuotas,
): QuotaForm {
  const form = {} as QuotaForm

  for (const { key, quota } of rows) {
    const own = quotas[key]

    form[key] = {
      useDefault: own === null,

      value: String(QUOTA_INPUTS[key].toInput(own ?? quota.limit)),
    }
  }

  return form
}

/** Converte o formulário para as unidades da API e aponta os erros por campo. */

function parseQuotaForm(
  form: QuotaForm,
): {
  values: InstitutionQuotas

  errors: QuotaErrors
} {
  const values: InstitutionQuotas = {
    transcriptionMinutes: null,

    llmTokens: null,

    storageBytes: null,
  }

  const errors: QuotaErrors = {}

  for (const key of QUOTA_KEYS) {
    const draft = form[key]

    if (draft.useDefault) continue

    const input = QUOTA_INPUTS[key]

    const raw = draft.value.trim().replace(",", ".")

    const number = Number(raw)

    if (!raw || !Number.isFinite(number) || number <= 0) {
      errors[key] = "Informe um número maior que zero."
    } else if (input.integer && !Number.isInteger(number)) {
      errors[key] = "Use um número inteiro."
    } else if (input.fromInput(number) < 1) {
      errors[key] = "Informe um número maior que zero."
    } else if (input.fromInput(number) > QUOTA_MAX[key]) {
      errors[key] =
        `O máximo é ${numberFormat.format(input.toInput(QUOTA_MAX[key]))} ${input.unitLabel}.`
    } else {
      values[key] = input.fromInput(number)
    }
  }

  return { values, errors }
}

function UsagePanel({
  usage,

  quotas,

  saveQuotas,
}: {
  usage: InstitutionUsage

  quotas?: InstitutionQuotas

  saveQuotas?: (changes: Partial<InstitutionQuotas>) => Promise<unknown>
}) {
  const rows: UsageRow[] = [
    {
      key: "transcriptionMinutes",

      label: "Transcrição",

      quota: usage.transcriptionMinutes,

      note: `Mensal, renova em ${formatRenewal(usage.periodEnd)}`,
    },

    {
      key: "llmTokens",

      label: "Tokens de IA",

      quota: usage.llmTokens,

      note: `Mensal, renova em ${formatRenewal(usage.periodEnd)}`,
    },

    {
      key: "storageBytes",

      label: "Armazenamento",

      quota: usage.storageBytes,

      note: "Mídias armazenadas; excluir mídias libera espaço",
    },
  ]

  const [form, setForm] = useState<QuotaForm | null>(null)

  const [errors, setErrors] = useState<QuotaErrors>({})

  const [formError, setFormError] = useState("")

  const [saving, setSaving] = useState(false)

  const startEditing = () => {
    if (!quotas) return

    setErrors({})

    setFormError("")

    setForm(initialQuotaForm(rows, quotas))
  }

  const updateDraft = (key: QuotaKey, draft: Partial<QuotaDraft>) => {
    if (!form) return

    setForm({ ...form, [key]: { ...form[key], ...draft } })

    setErrors({ ...errors, [key]: undefined })
  }

  const submit = async () => {
    if (!form || !quotas || !saveQuotas) return

    setFormError("")

    const parsed = parseQuotaForm(form)

    setErrors(parsed.errors)

    if (Object.keys(parsed.errors).length > 0) return

    // Envia só as cotas alteradas; `null` volta ao padrão da plataforma.

    const changes: Partial<InstitutionQuotas> = {}

    for (const key of QUOTA_KEYS) {
      if (parsed.values[key] !== quotas[key]) changes[key] = parsed.values[key]
    }

    if (Object.keys(changes).length === 0) {
      setForm(null)

      return
    }

    setSaving(true)

    try {
      await saveQuotas(changes)

      setForm(null)
    } catch (error) {
      const fieldErrors: QuotaErrors = {}

      if (error instanceof ApiProblemError) {
        for (const item of error.errors) {
          const key = QUOTA_API_FIELDS[item.field]

          if (key) fieldErrors[key] = item.message
        }
      }

      setErrors(fieldErrors)

      setFormError(describeApiError(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="panel institution-card" aria-label="Consumo e cotas">
      <div className="institution-card__heading">
        <span>
          <Icon name="layers" size={28} />
        </span>
        <div>
          <h2>Consumo e cotas</h2>
          <p>
            Ao esgotar uma cota, novas solicitações desse recurso são bloqueadas
            e os administradores são avisados por e-mail.
          </p>
        </div>
      </div>
      {form ? (
        <form
          className="form-stack"
          aria-label="Alterar cotas"
          noValidate
          onSubmit={(event) => {
            event.preventDefault()

            void submit()
          }}
        >
          {formError && (
            <div className="form-alert" role="alert">
              {formError}
            </div>
          )}
          {rows.map(({ key, quota }) => {
            const input = QUOTA_INPUTS[key]

            const draft = form[key]

            return (
              <div key={key} className="form-stack">
                <Field
                  label={input.label}
                  type="number"
                  inputMode={input.integer ? "numeric" : "decimal"}
                  min={input.integer ? 1 : 0.01}
                  step={input.integer ? 1 : "any"}
                  value={draft.value}
                  disabled={draft.useDefault || saving}
                  error={errors[key]}
                  hint={`Consumo atual: ${formatQuota(quota.used, quota.unit)}. Abaixo do consumo, a cota fica esgotada.`}
                  onChange={(event) =>
                    updateDraft(key, { value: event.target.value })
                  }
                />
                <label className="template-field-checkbox">
                  <input
                    type="checkbox"
                    checked={draft.useDefault}
                    disabled={saving}
                    onChange={(event) =>
                      updateDraft(
                        key,

                        event.target.checked
                          ? {
                              useDefault: true,

                              value: String(input.toInput(quota.defaultLimit)),
                            }
                          : { useDefault: false },
                      )
                    }
                  />
                  <span>
                    {input.defaultLabel} (
                    {formatQuota(quota.defaultLimit, quota.unit)})
                  </span>
                </label>
              </div>
            )
          })}
          <div className="form-actions">
            <Button
              variant="secondary"
              disabled={saving}
              onClick={() => setForm(null)}
            >
              Cancelar
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Salvando..." : "Salvar cotas"}
            </Button>
          </div>
        </form>
      ) : (
        <>
          <dl className="details-grid">
            {rows.map(({ key, label, quota, note }) => (
              <div key={key}>
                <dt>{label}</dt>
                <dd>
                  {formatQuota(quota.used, quota.unit)} de{" "}
                  {formatQuota(quota.limit, quota.unit)} (
                  {numberFormat.format(quota.percentUsed)}%)
                  {quota.exceeded && (
                    <strong className="field__error"> Cota esgotada</strong>
                  )}
                </dd>
                <div
                  className="upload-progress"
                  role="progressbar"
                  aria-label={`Consumo de ${label.toLowerCase()}`}
                  aria-valuenow={Math.min(100, Math.round(quota.percentUsed))}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <div
                    className="upload-progress__bar"
                    style={{ width: `${Math.min(100, quota.percentUsed)}%` }}
                  />
                </div>
                <small className="muted">
                  {note}
                  {quotas &&
                    (quotas[key] === null
                      ? " · Padrão da plataforma"
                      : " · Cota própria da instituição")}
                </small>
              </div>
            ))}
          </dl>
          {saveQuotas && quotas && (
            <div className="form-actions">
              <Button variant="secondary" icon="edit" onClick={startEditing}>
                Alterar cotas
              </Button>
            </div>
          )}
        </>
      )}
    </section>
  )
}

interface PolicyOption {
  key: string

  label: string

  description: string

  checked: boolean

  change: (value: boolean) => Promise<unknown>
}

function PoliciesPanel({
  policies,

  isAdmin,
}: {
  policies: InstitutionPolicies

  isAdmin: boolean
}) {
  const [pending, setPending] = useState<string | null>(null)

  const [error, setError] = useState("")

  const apply = async (option: PolicyOption, value: boolean) => {
    setError("")

    setPending(option.key)

    try {
      await option.change(value)
    } catch (err) {
      setError(describeApiError(err))
    } finally {
      setPending(null)
    }
  }

  const options: PolicyOption[] = [
    {
      key: "self-approval",

      label: "Permitir que o autor aprove o próprio documento",

      description:
        "Desabilitado por padrão: a aprovação exige outro usuário ativo da instituição (RN-07).",

      checked: policies.allowAuthorSelfApproval,

      change: policies.setAllowAuthorSelfApproval,
    },

    {
      key: "ai-consent",

      label: "Autorizar o processamento por IA em nuvem",

      description:
        "Necessário para transcrição e geração de documentos por provedores de IA externos (RN-15).",

      checked: policies.aiProcessingEnabled,

      change: policies.setAiProcessingEnabled,
    },
  ]

  return (
    <section
      className="panel institution-card"
      aria-label="Políticas da instituição"
    >
      <div className="institution-card__heading">
        <span>
          <Icon name="shield" size={28} />
        </span>
        <div>
          <h2>Políticas da instituição</h2>
          <p>As alterações ficam registradas na trilha de auditoria.</p>
        </div>
      </div>
      {error && (
        <div className="form-alert" role="alert">
          {error}
        </div>
      )}
      <div className="form-stack">
        {options.map((option) => (
          <label key={option.key} className="template-field-checkbox">
            <input
              type="checkbox"
              checked={option.checked}
              disabled={!isAdmin || pending !== null}
              onChange={(event) => void apply(option, event.target.checked)}
            />
            <span>
              <strong>{option.label}</strong>
              <br />
              <small className="muted">{option.description}</small>
            </span>
          </label>
        ))}
      </div>
    </section>
  )
}
