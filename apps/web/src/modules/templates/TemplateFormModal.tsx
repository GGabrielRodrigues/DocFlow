import { FormEvent, useState } from "react"
import { Icon } from "@/components/Icon"
import { Button, Field, Modal, SelectField } from "@/components/ui"
import type {
  DocumentItem,
  SaveTemplateInput,
  Template,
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

function slugifyKey(label: string, fallbackIndex: number): string {
  const slug = label
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_|_$/g, "")
  return slug || `campo_${fallbackIndex}`
}

export interface TemplateFormModalProps {
  template?: Template
  onSave: (input: SaveTemplateInput) => void
  onClose: () => void
}

export function TemplateFormModal({
  template,
  onSave,
  onClose,
}: TemplateFormModalProps) {
  const latestVersion = template?.versions?.[template.versions.length - 1]
  const [name, setName] = useState(template?.name ?? "")
  const [type, setType] = useState<DocumentItem["type"]>(
    template?.type ?? "Ata",
  )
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
    const validFields = fields
      .map((field, index) => ({
        ...field,
        label: field.label.trim(),
        key: slugifyKey(field.label.trim(), index + 1),
        hint: field.hint?.trim() || undefined,
      }))
      .filter((field) => field.label.length > 0)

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
            onChange={(event) =>
              setType(event.target.value as DocumentItem["type"])
            }
          >
            <option value="Ata">Ata</option>
            <option value="Ofício">Ofício</option>
            <option value="Prestação de contas">Prestação de contas</option>
          </SelectField>
        </div>

        <Field
          label="Descrição do modelo"
          placeholder="Explique quando este modelo deve ser utilizado pela equipe"
          value={description}
          onChange={(event) => setDescription(event.target.value)}
        />

        {template && (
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
                    {FIELD_FORMATS.map((fmt) => (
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
