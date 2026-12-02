import { FormEvent, useState } from "react"
import { Icon } from "@/components/Icon"
import { Button, Field, Modal, SelectField } from "@/components/ui"
import type {
  SaveTemplateInput,
  Template,
  TemplateCategory,
  TemplateField,
  TemplateFieldFormat,
} from "@/lib/types"

const FIELD_FORMATS: TemplateFieldFormat[] = [
  "Texto",
  "Data",
  "Lista",
  "Número",
  "Moeda",
]

export const TEMPLATE_CATEGORIES: TemplateCategory[] = [
  "Ata",
  "Ofício",
  "Memorando",
  "Prestação de contas",
]

/** Palavras do Jinja que não podem ser usadas como nome de variável no corpo. */
const RESERVED_KEYS = new Set([
  "and",
  "or",
  "not",
  "in",
  "is",
  "if",
  "else",
  "true",
  "false",
  "none",
  "loop",
  "item",
])

const MAX_KEY_LENGTH = 64

/** Chave em snake_case ASCII começando por letra, como a API exige. */
function slugifyKey(label: string, fallbackIndex: number): string {
  let slug = label
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_|_$/g, "")
  if (!slug) slug = `campo_${fallbackIndex}`
  if (!/^[a-z]/.test(slug)) slug = `campo_${slug}`
  if (RESERVED_KEYS.has(slug)) slug = `${slug}_campo`
  return slug.slice(0, MAX_KEY_LENGTH).replace(/_$/, "")
}

function uniqueKey(key: string, used: Set<string>): string {
  let candidate = key
  for (let suffix = 2; used.has(candidate); suffix += 1) {
    const tail = `_${suffix}`
    candidate = `${key.slice(0, MAX_KEY_LENGTH - tail.length)}${tail}`
  }
  used.add(candidate)
  return candidate
}

export interface TemplateFormModalProps {
  template?: Template
  onSave: (input: SaveTemplateInput) => void
  onClose: () => void
  /** Formatos de campo oferecidos; a API não tem "Número" nem "Moeda". */
  fieldFormats?: TemplateFieldFormat[]
  /** A API não guarda nota de versão; sem ela o campo fica oculto. */
  allowChangeNote?: boolean
}

export function TemplateFormModal({
  template,
  onSave,
  onClose,
  fieldFormats = FIELD_FORMATS,
  allowChangeNote = true,
}: TemplateFormModalProps) {
  const latestVersion = template?.versions?.[template.versions.length - 1]
  // Campos já publicados mantêm a chave mesmo se o rótulo mudar (estável entre versões).
  const [publishedFieldIds] = useState(
    () => new Set(latestVersion?.fields.map((field) => field.id) ?? []),
  )
  const [name, setName] = useState(template?.name ?? "")
  const [type, setType] = useState<TemplateCategory>(template?.type ?? "Ata")
  const categoryOptions =
    template && !TEMPLATE_CATEGORIES.includes(template.type)
      ? [...TEMPLATE_CATEGORIES, template.type]
      : TEMPLATE_CATEGORIES
  const [description, setDescription] = useState(template?.description ?? "")
  const [changeNote, setChangeNote] = useState("")
  const [fields, setFields] = useState<TemplateField[]>(
    latestVersion?.fields.length
      ? latestVersion.fields.map((f) => ({ ...f }))
      : [
          {
            id: crypto.randomUUID(),
            key: "titulo",
            label: "Título do documento",
            format: "Texto",
            required: true,
            hint: "",
          },
        ],
  )
  const [error, setError] = useState("")

  const addField = () => {
    setFields((prev) => [
      ...prev,
      {
        id: crypto.randomUUID(),
        key: `campo_${prev.length + 1}`,
        label: "",
        format: "Texto",
        required: false,
        hint: "",
      },
    ])
  }

  const removeField = (fieldId: string) => {
    setFields((prev) => prev.filter((item) => item.id !== fieldId))
  }

  const updateField = (fieldId: string, patch: Partial<TemplateField>) => {
    setFields((prev) =>
      prev.map((item) => (item.id === fieldId ? { ...item, ...patch } : item)),
    )
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    if (!name.trim()) {
      setError("Informe o nome do modelo.")
      return
    }
    const filledFields = fields
      .map((field) => ({
        ...field,
        label: field.label.trim(),
        hint: field.hint?.trim() || undefined,
      }))
      .filter((field) => field.label.length > 0)
    const usedKeys = new Set(
      filledFields
        .filter((field) => publishedFieldIds.has(field.id))
        .map((field) => field.key),
    )
    const validFields = filledFields.map((field, index) =>
      publishedFieldIds.has(field.id)
        ? field
        : {
            ...field,
            key: uniqueKey(slugifyKey(field.label, index + 1), usedKeys),
          },
    )

    if (validFields.length === 0) {
      setError("Adicione pelo menos um campo com nome preenchido.")
      return
    }

    onSave({
      id: template?.id,
      name: name.trim(),
      type,
      description: description.trim() || "Modelo personalizado da instituição.",
      fields: validFields,
      changeNote: changeNote.trim() || undefined,
    })
    onClose()
  }

  const nextVersionNumber = (template?.currentVersion ?? 0) + 1

  return (
    <Modal
      eyebrow={template ? "NOVA VERSÃO DE MODELO" : "NOVO MODELO"}
      title={
        template
          ? `Editar "${template.name}" (publicar v${nextVersionNumber})`
          : "Criar modelo institucional"
      }
      description={
        template
          ? "Alterações em campos e estrutura publicam uma nova versão imutável, preservando o histórico para documentos já gerados."
          : "Defina categoria, campos e regras de preenchimento para padronizar documentos da instituição."
      }
      onClose={onClose}
    >
      <form className="form-stack" onSubmit={handleSubmit}>
        {error && (
          <div className="form-alert" role="alert">
            {error}
          </div>
        )}

        <div className="form-grid">
          <Field
            label="Nome do modelo"
            placeholder="Ex.: Ata do Conselho Escolar"
            value={name}
            onChange={(event) => {
              setName(event.target.value)
              setError("")
            }}
          />
          <SelectField
            label="Categoria"
            value={type}
            onChange={(event) => setType(event.target.value)}
          >
            {categoryOptions.map((category) => (
              <option key={category} value={category}>
                {category}
              </option>
            ))}
          </SelectField>
        </div>

        <Field
          label="Descrição do modelo"
          placeholder="Explique quando este modelo deve ser utilizado pela equipe"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />

        {template && allowChangeNote && (
          <Field
            label="Nota da nova versão"
            optional
            placeholder={`Ex.: Adicionado campo de prazo e assinaturas (v${nextVersionNumber})`}
            value={changeNote}
            onChange={(event) => setChangeNote(event.target.value)}
          />
        )}

        <div className="template-fields-builder">
          <div className="template-fields-builder__header">
            <strong>Campos do modelo ({fields.length})</strong>
            <Button variant="secondary" icon="plus" onClick={addField}>
              Adicionar campo
            </Button>
          </div>

          <div className="template-fields-builder__list">
            {fields.map((field, index) => (
              <div className="template-field-row" key={field.id}>
                <div className="template-field-row__main">
                  <Field
                    label={`Campo ${index + 1}`}
                    placeholder="Ex.: Data da reunião"
                    value={field.label}
                    onChange={(event) =>
                      updateField(field.id, { label: event.target.value })
                    }
                  />
                  <SelectField
                    label="Formato"
                    value={field.format}
                    onChange={(event) =>
                      updateField(field.id, {
                        format: event.target.value as TemplateFieldFormat,
                      })
                    }
                  >
                    {(fieldFormats.includes(field.format)
                      ? fieldFormats
                      : [...fieldFormats, field.format]
                    ).map((fmt) => (
                      <option key={fmt} value={fmt}>
                        {fmt}
                      </option>
                    ))}
                  </SelectField>
                </div>

                <div className="template-field-row__footer">
                  <label className="template-field-checkbox">
                    <input
                      type="checkbox"
                      checked={field.required}
                      onChange={(event) =>
                        updateField(field.id, {
                          required: event.target.checked,
                        })
                      }
                    />
                    <span>Obrigatório</span>
                  </label>
                  {fields.length > 1 && (
                    <button
                      type="button"
                      className="icon-button icon-button--danger"
                      onClick={() => removeField(field.id)}
                      aria-label={`Remover campo ${index + 1}`}
                      title="Remover campo"
                    >
                      <Icon name="trash" size={15} />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" icon="check">
            {template
              ? `Publicar versão v${nextVersionNumber}`
              : "Criar modelo (v1)"}
          </Button>
        </div>
      </form>
    </Modal>
  )
}
