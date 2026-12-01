import { useState } from "react"
import { Icon } from "@/components/Icon"
import { Badge, Button, EmptyState, PageHeader } from "@/components/ui"
import type { DocumentItem, SaveTemplateInput, Template } from "@/lib/types"
import { TemplateFormModal } from "./TemplateFormModal"
import { TemplatePreviewModal } from "./TemplatePreviewModal"

type TemplateFilterTab = "Todos" | "Ativos" | "Inativos" | "Padrão do sistema"

export interface TemplatesPageProps {
  templates: Template[]
  isAdmin?: boolean
  onUse: () => void
  onSaveTemplate?: (input: SaveTemplateInput) => void
  onToggleStatus?: (templateId: string) => void
}

export function TemplatesPage({
  templates,
  isAdmin = false,
  onUse,
  onSaveTemplate,
  onToggleStatus,
}: TemplatesPageProps) {
  const [query, setQuery] = useState("")
  const [categoryFilter, setCategoryFilter] =
    useState<"Todas as categorias" | DocumentItem["type"]>(
      "Todas as categorias",
    )
  const [tab, setTab] = useState<TemplateFilterTab>("Todos")

  const [formTarget, setFormTarget] = useState<Template | "new" | null>(null)
  const [previewTarget, setPreviewTarget] = useState<Template | null>(null)

  const visible = templates.filter((template) => {
    const status = template.status ?? "Ativo"
    const normalizedQuery = query.trim().toLowerCase()
    const matchesQuery =
      !normalizedQuery ||
      template.name.toLowerCase().includes(normalizedQuery) ||
      template.description.toLowerCase().includes(normalizedQuery)
    const matchesCategory =
      categoryFilter === "Todas as categorias" ||
      template.type === categoryFilter
    const matchesTab =
      tab === "Todos" ||
      (tab === "Ativos" && status === "Ativo") ||
      (tab === "Inativos" && status === "Inativo") ||
      (tab === "Padrão do sistema" && Boolean(template.isSystemDefault))

    return matchesQuery && matchesCategory && matchesTab
  })

  return (
    <>
      <PageHeader
        eyebrow="MODELOS"
        title="Modelos de documentos"
        description="Consulte modelos padrão do sistema e gerencie modelos institucionais com campos, regras de preenchimento e versionamento."
        action={
          isAdmin && onSaveTemplate ? (
            <Button icon="plus" onClick={() => setFormTarget("new")}>
              Novo modelo
            </Button>
          ) : undefined
        }
      />

      <section className="panel" style={{ marginBottom: "18px" }}>
        <div className="toolbar" style={{ borderBottom: 0 }}>
          <div className="toolbar__controls">
            <label className="search">
              <Icon name="search" size={17} />
              <input
                aria-label="Buscar modelos por nome ou descrição"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Buscar por nome ou descrição..."
              />
            </label>
            <span className="select-wrap">
              <select
                aria-label="Filtrar modelos por categoria"
                className="input toolbar__select"
                value={categoryFilter}
                onChange={(event) =>
                  setCategoryFilter(
                    event.target
                      .value as "Todas as categorias" | DocumentItem["type"],
                  )
                }
              >
                <option value="Todas as categorias">Todas as categorias</option>
                <option value="Ata">Ata</option>
                <option value="Ofício">Ofício</option>
                <option value="Prestação de contas">Prestação de contas</option>
              </select>
              <Icon name="chevron" size={14} />
            </span>
          </div>

          <div
            className="filter-tabs"
            role="group"
            aria-label="Filtrar modelos por status ou origem"
          >
            {([
              "Todos",
              "Ativos",
              "Inativos",
              "Padrão do sistema",
            ] as TemplateFilterTab[]).map((item) => (
              <button
                type="button"
                key={item}
                className={tab === item ? "active" : ""}
                aria-pressed={tab === item}
                onClick={() => setTab(item)}
              >
                {item}
              </button>
            ))}
          </div>
        </div>
      </section>

      {visible.length === 0 ? (
        <section className="panel">
          <EmptyState
            icon="layers"
            title="Nenhum modelo encontrado"
            description="Ajuste os filtros ou crie um novo modelo institucional."
            action={
              isAdmin && onSaveTemplate ? (
                <Button icon="plus" onClick={() => setFormTarget("new")}>
                  Novo modelo
                </Button>
              ) : undefined
            }
          />
        </section>
      ) : (
        <div className="card-grid">
          {visible.map((template) => {
            const status = template.status ?? "Ativo"
            const versionNumber = template.currentVersion ?? 1
            const latestVersion =
              template.versions?.[template.versions.length - 1]
            const fieldsCount = latestVersion?.fields.length ?? 0
            const requiredCount =
              latestVersion?.fields.filter((f) => f.required).length ?? 0

            return (
              <article className="template-card" key={template.id}>
                <div className="template-card__top">
                  <span className="template-card__icon">
                    <Icon name="layers" />
                  </span>
                  <div className="template-card__badges">
                    <span className="status-pill">v{versionNumber}</span>
                    <Badge status={status} />
                  </div>
                </div>

                <span className="eyebrow">
                  {template.type} ·{" "}
                  {template.isSystemDefault
                    ? "Padrão do sistema"
                    : "Institucional"}
                </span>
                <h3>{template.name}</h3>
                <p>{template.description}</p>

                {fieldsCount > 0 && (
                  <small className="muted">
                    {fieldsCount} {fieldsCount === 1 ? "campo" : "campos"} ·{" "}
                    {requiredCount}{" "}
                    {requiredCount === 1 ? "obrigatório" : "obrigatórios"}
                  </small>
                )}

                <div className="template-card__actions">
                  <Button
                    variant="secondary"
                    onClick={() => setPreviewTarget(template)}
                  >
                    Pré-visualizar
                  </Button>
                  {status === "Ativo" && (
                    <Button onClick={onUse}>Usar modelo</Button>
                  )}
                  {isAdmin && !template.isSystemDefault && onSaveTemplate && (
                    <Button
                      variant="secondary"
                      icon="edit"
                      onClick={() => setFormTarget(template)}
                      ariaLabel={`Editar modelo ${template.name}`}
                    >
                      Nova versão
                    </Button>
                  )}
                  {isAdmin && !template.isSystemDefault && onToggleStatus && (
                    <Button
                      variant="secondary"
                      onClick={() => onToggleStatus(template.id)}
                      ariaLabel={
                        status === "Ativo"
                          ? `Desativar modelo ${template.name}`
                          : `Ativar modelo ${template.name}`
                      }
                    >
                      {status === "Ativo" ? "Desativar" : "Ativar"}
                    </Button>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}

      {formTarget && onSaveTemplate && (
        <TemplateFormModal
          template={formTarget === "new" ? undefined : formTarget}
          onSave={onSaveTemplate}
          onClose={() => setFormTarget(null)}
        />
      )}

      {previewTarget && (
        <TemplatePreviewModal
          template={previewTarget}
          onUse={onUse}
          onClose={() => setPreviewTarget(null)}
        />
      )}
    </>
  )
}
