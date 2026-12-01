import { useState } from "react"
import { Badge, Button, Modal } from "@/components/ui"
import { formatDateTime } from "@/lib/formatters"
import type { Template } from "@/lib/types"

export interface TemplatePreviewModalProps {
  template: Template
  onUse: () => void
  onClose: () => void
}

export function TemplatePreviewModal({
  template,
  onUse,
  onClose,
}: TemplatePreviewModalProps) {
  const versions = template.versions ?? []
  const latestVersionNumber =
    template.currentVersion ?? versions[versions.length - 1]?.versionNumber ?? 1

  const [selectedVersionNumber, setSelectedVersionNumber] =
    useState(latestVersionNumber)

  const selectedVersion =
    versions.find((v) => v.versionNumber === selectedVersionNumber) ??
    versions[versions.length - 1]

  const isActive = (template.status ?? "Ativo") === "Ativo"

  return (
    <Modal
      eyebrow="PRÉ-VISUALIZAÇÃO DO MODELO"
      title={template.name}
      description={`${template.type} · ${
        template.isSystemDefault ? "Padrão do sistema" : "Modelo institucional"
      }`}
      onClose={onClose}
    >
      <div className="form-stack">
        <div className="template-preview-meta">
          <Badge status={template.status ?? "Ativo"} />
          {versions.length > 0 && (
            <label className="template-version-select">
              <span>Versão:</span>
              <select
                className="input"
                aria-label="Selecionar versão do modelo"
                value={selectedVersionNumber}
                onChange={(event) =>
                  setSelectedVersionNumber(Number(event.target.value))
                }
              >
                {versions.map((ver) => (
                  <option key={ver.versionNumber} value={ver.versionNumber}>
                    v{ver.versionNumber}
                    {ver.versionNumber === latestVersionNumber
                      ? " (atual)"
                      : ""}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>

        <p className="muted" style={{ margin: 0 }}>
          {template.description}
        </p>

        {selectedVersion && (
          <div
            className="template-preview-sheet"
            role="region"
            aria-label="Estrutura do modelo"
          >
            <div className="template-preview-sheet__header">
              <strong>
                Versão v{selectedVersion.versionNumber} —{" "}
                {selectedVersion.changeNote}
              </strong>
              <small className="muted">
                Publicada em {formatDateTime(selectedVersion.createdAt)}
              </small>
            </div>

            <div className="template-preview-fields">
              {selectedVersion.fields.map((field) => (
                <div className="template-preview-field" key={field.id}>
                  <div className="template-preview-field__top">
                    <strong>{field.label}</strong>
                    <span className="template-preview-field__tags">
                      <span className="status-pill">{field.format}</span>
                      <span className="status-pill">
                        {field.required ? "Obrigatório" : "Opcional"}
                      </span>
                    </span>
                  </div>
                  {field.hint && <small className="muted">{field.hint}</small>}
                  <div className="template-preview-field__placeholder">
                    [{field.key}]
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>
            Fechar
          </Button>
          {isActive && (
            <Button
              icon="plus"
              onClick={() => {
                onUse()
                onClose()
              }}
            >
              Usar este modelo
            </Button>
          )}
        </div>
      </div>
    </Modal>
  )
}
