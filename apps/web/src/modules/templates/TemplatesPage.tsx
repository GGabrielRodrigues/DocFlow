import { type ReactNode, useMemo, useState } from "react"
import { Icon } from "@/components/Icon"
import { Badge, Button, EmptyState, Modal, PageHeader } from "@/components/ui"
import { ApiProblemError } from "@/lib/http-client"
import { useQuery } from "@/lib/query"
import type {
  SaveTemplateInput,
  Template,
  TemplateCategory,
  TemplateFieldFormat,
  TemplateVersion,
} from "@/lib/types"
import { TEMPLATE_CATEGORIES, TemplateFormModal } from "./TemplateFormModal"
import { TemplatePreviewModal } from "./TemplatePreviewModal"
import { templateVersionsQueryKey } from "./templates-api"

type TemplateFilterTab = "Todos" | "Ativos" | "Inativos" | "Padrão do sistema"

export interface TemplatesPageProps {
  templates: Template[]
  isAdmin?: boolean
  onUse: () => void
  onSaveTemplate?: (input: SaveTemplateInput) => void
  onToggleStatus?: (templateId: string) => void
  /**
   * Carrega o histórico de versões sob demanda (API: a listagem não traz os campos).
   * Sem ele, usa `template.versions` (mock).
   */
  loadVersions?: (templateId: string) => Promise<TemplateVersion[]>
  fieldFormats?: TemplateFieldFormat[]
  allowChangeNote?: boolean
}

function versionsErrorMessage(error: unknown): string {
  if (error instanceof ApiProblemError) {
    const message = error.detail || error.title
    return error.requestId ? `${message} (código: ${error.requestId})` : message
  }
  return error instanceof Error
    ? error.message
    : "Não foi possível carregar as versões do modelo."
}

interface TemplateVersionsGateProps {
  template: Template
  loadVersions?: (templateId: string) => Promise<TemplateVersion[]>
  onClose: () => void
  children: (template: Template) => ReactNode
}

/** Busca as versões do modelo antes de abrir a pré-visualização ou o formulário. */
function TemplateVersionsGate({
  template,
  loadVersions,
  onClose,
  children,
}: TemplateVersionsGateProps) {
  const queryKey = useMemo(
    () => templateVersionsQueryKey(template.id),
    [template.id],
  )
  const versionsQuery = useQuery<TemplateVersion[] | undefined>({
    queryKey,
    queryFn: () => loadVersions?.(template.id),
    enabled: Boolean(loadVersions),
  })

  if (!loadVersions) return <>{children(template)}</>

  if (versionsQuery.data) {
    return <>{children({ ...template, versions: versionsQuery.data })}</>
  }

  return (
    <Modal eyebrow="MODELO" title={template.name} onClose={onClose}>
      <div className="form-stack">
        {versionsQuery.error ? (
          <div className="form-alert" role="alert">
            {versionsErrorMessage(versionsQuery.error)}
          </div>
        ) : (
          <p className="muted" role="status">
            Carregando versões do modelo...
          </p>
        )}
        <div className="form-actions">
          <Button variant="secondary" onClick={onClose}>
            Fechar
          </Button>
        </div>
      </div>
    </Modal>
  )
}

export function TemplatesPage({
  templates,
  isAdmin = false,
  onUse,
  onSaveTemplate,
  onToggleStatus,
  loadVersions,
  fieldFormats,
  allowChangeNote,
}: TemplatesPageProps) {
  const [query, setQuery] = useState("")
  const [categoryFilter, setCategoryFilter] =
    useState<"Todas as categorias" | TemplateCategory>("Todas as categorias")
  const categoryOptions = useMemo(
    () => [
      ...TEMPLATE_CATEGORIES,
      ...new Set(
        templates
          .map((template) => template.type)
          .filter((category) => !TEMPLATE_CATEGORIES.includes(category)),
      ),
    ],
    [templates],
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
                onChange={(event) => setCategoryFilter(event.target.value)}
              >
                <option value="Todas as categorias">Todas as categorias</option>
                {categoryOptions.map((category) => (
                  <option key={category} value={category}>
                    {category}
                  </option>
                ))}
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

      {formTarget === "new" && onSaveTemplate && (
        <TemplateFormModal
          onSave={onSaveTemplate}
          onClose={() => setFormTarget(null)}
          fieldFormats={fieldFormats}
          allowChangeNote={allowChangeNote}
        />
      )}

      {formTarget && formTarget !== "new" && onSaveTemplate && (
        <TemplateVersionsGate
          template={formTarget}
          loadVersions={loadVersions}
          onClose={() => setFormTarget(null)}
        >
          {(template) => (
            <TemplateFormModal
              template={template}
              onSave={onSaveTemplate}
              onClose={() => setFormTarget(null)}
              fieldFormats={fieldFormats}
              allowChangeNote={allowChangeNote}
            />
          )}
        </TemplateVersionsGate>
      )}

      {previewTarget && (
        <TemplateVersionsGate
          template={previewTarget}
          loadVersions={loadVersions}
          onClose={() => setPreviewTarget(null)}
        >
          {(template) => (
            <TemplatePreviewModal
              template={template}
              onUse={onUse}
              onClose={() => setPreviewTarget(null)}
            />
          )}
        </TemplateVersionsGate>
      )}
    </>
  )
}
