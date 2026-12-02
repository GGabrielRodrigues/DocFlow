import { useState } from "react"
import { Icon } from "@/components/Icon"
import { Button, Field, PageHeader, SelectField } from "@/components/ui"
import type { Institution } from "@/lib/types"
import { describeApiError } from "./admin-api"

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
}

export function InstitutionPage({
  institution,
  isAdmin,
  save,
  policies,
  lockedIdentity = false,
  loadError,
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
      {policies && <PoliciesPanel policies={policies} isAdmin={isAdmin} />}
    </>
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
