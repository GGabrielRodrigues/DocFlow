import { docflowTypedApi } from "@/lib/api-client"
import type {
  TemplateDetail,
  TemplateFieldDefinition,
  TemplateListItem,
  TemplateVersionInput,
  TemplateVersionSummary,
} from "@/lib/api-schema.gen"
import type {
  SaveTemplateInput,
  Template,
  TemplateCategory,
  TemplateField,
  TemplateFieldFormat,
  TemplateVersion,
} from "@/lib/types"

/** Integração da biblioteca de modelos com a API real (FE-21). */

type ApiFieldType = TemplateFieldDefinition["type"]

/** Categorias dos modelos padrão (`SYSTEM_DEFAULT_TEMPLATES`) ↔ rótulos do front. */
const CATEGORY_LABELS: Record<string, TemplateCategory> = {
  ATA: "Ata",
  OFICIO: "Ofício",
  MEMORANDO: "Memorando",
  PRESTACAO_CONTAS: "Prestação de contas",
}

const CATEGORY_CODES: Record<string, string> = Object.fromEntries(
  Object.entries(CATEGORY_LABELS).map(([code, label]) => [label, code]),
)

const FORMAT_LABELS: Record<ApiFieldType, TemplateFieldFormat> = {
  text: "Texto",
  date: "Data",
  list: "Lista",
}

/**
 * A API só tipa campos como texto, data ou lista. "Número" e "Moeda" (só no mock)
 * viram texto livre; em modo API o formulário nem oferece esses formatos.
 */
const FORMAT_TYPES: Record<TemplateFieldFormat, ApiFieldType> = {
  Texto: "text",
  Data: "date",
  Lista: "list",
  Número: "text",
  Moeda: "text",
}

/** Formatos de campo aceitos pela API (`TemplateFieldDefinition.type`). */
export const API_FIELD_FORMATS: TemplateFieldFormat[] = [
  "Texto",
  "Data",
  "Lista",
]

/** Regras de validação aceitas pela API por tipo de campo (`_FIELD_RULES`). */
const VALIDATION_RULES: Record<ApiFieldType, readonly string[]> = {
  text: ["min_length", "max_length", "pattern"],
  date: ["min_date", "max_date"],
  list: ["min_items", "max_items", "item_pattern"],
}

/** A API aceita no máximo 100 itens por página em modelos e versões. */
export const TEMPLATES_PAGE_SIZE = 100

const TEMPLATES_QUERY_ROOT = ["api", "templates"] as const
const ADMIN_TEMPLATES_QUERY_KEY = [...TEMPLATES_QUERY_ROOT, "all"] as const
const ACTIVE_TEMPLATES_QUERY_KEY = [...TEMPLATES_QUERY_ROOT, "active"] as const

/** Chave da listagem; só administradores podem pedir os modelos inativos. */
export function templatesQueryKey(includeInactive: boolean) {
  return includeInactive
    ? ADMIN_TEMPLATES_QUERY_KEY
    : ACTIVE_TEMPLATES_QUERY_KEY
}

/** Prefixo comum à listagem e aos históricos de versões, para invalidação. */
export const TEMPLATES_QUERY_KEY = TEMPLATES_QUERY_ROOT

export function templateVersionsQueryKey(templateId: string) {
  return ["api", "templates", "versions", templateId] as const
}

export function categoryLabel(category: string): TemplateCategory {
  return CATEGORY_LABELS[category.toUpperCase()] ?? category
}

export function categoryCode(category: TemplateCategory): string {
  return CATEGORY_CODES[category] ?? category.trim().toUpperCase()
}

export function mapApiTemplate(item: TemplateListItem): Template {
  return {
    id: item.id,
    institutionId: item.institution_id ?? "",
    name: item.name,
    type: categoryLabel(item.category),
    description: item.description ?? "",
    isSystemDefault: item.is_system_default,
    status: item.is_active ? "Ativo" : "Inativo",
    currentVersion: item.current_version_number,
    updatedAt: item.updated_at,
  }
}

export function mapApiField(field: TemplateFieldDefinition): TemplateField {
  const validation = field.validation ?? {}
  return {
    id: `fld-${field.key}`,
    key: field.key,
    label: field.label,
    format: FORMAT_LABELS[field.type] ?? "Texto",
    required: field.required,
    hint: field.description ?? undefined,
    validation: Object.keys(validation).length > 0 ? validation : undefined,
  }
}

export function mapApiVersion(
  version: TemplateVersionSummary,
): TemplateVersion {
  return {
    versionNumber: version.version_number,
    createdAt: version.created_at,
    // A API não guarda nota de versão: descreve a publicação pelo número e formato.
    changeNote:
      version.version_number === 1
        ? `Versão inicial (${version.body_format})`
        : `Versão publicada (${version.body_format})`,
    fields: version.fields_schema.map(mapApiField),
  }
}

export function toApiField(field: TemplateField): TemplateFieldDefinition {
  const type = FORMAT_TYPES[field.format] ?? "text"
  // Regras de outro tipo (ex.: o formato mudou) seriam recusadas pela API (422).
  const validation = Object.fromEntries(
    Object.entries(field.validation ?? {}).filter(([rule]) =>
      VALIDATION_RULES[type].includes(rule),
    ),
  )
  const definition: TemplateFieldDefinition = {
    key: field.key,
    label: field.label.trim(),
    type,
    required: field.required,
    validation,
  }
  const hint = field.hint?.trim()
  if (hint) definition.description = hint
  return definition
}

function escapeHtml(text: string): string {
  // Chaves também são escapadas para o texto não virar sintaxe Jinja.
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
    .replace(/\{/g, "&#123;")
    .replace(/\}/g, "&#125;")
}

/**
 * O formulário não edita o corpo do modelo. A API exige um corpo HTML/Jinja que só
 * referencie campos definidos, então montamos um corpo simples a partir dos campos.
 */
export function buildHtmlBody(
  name: string,
  fields: TemplateFieldDefinition[],
): string {
  const sections = fields.map((field) => {
    const value =
      field.type === "list"
        ? `<ul>{% for item in ${field.key} %}<li>{{ item }}</li>{% endfor %}</ul>`
        : `<p>{{ ${field.key} }}</p>`
    const section = `<h2>${escapeHtml(field.label)}</h2>${value}`
    return field.required
      ? section
      : `{% if ${field.key} %}${section}{% endif %}`
  })
  return `<h1>${escapeHtml(name)}</h1>${sections.join("")}`
}

function normalizeFields(fields: TemplateFieldDefinition[]): string {
  return JSON.stringify(
    fields.map((field) => ({
      key: field.key,
      label: field.label,
      type: field.type,
      required: field.required,
      description: field.description || null,
      validation: Object.fromEntries(
        Object.entries(field.validation ?? {}).sort(([a], [b]) =>
          a.localeCompare(b),
        ),
      ),
    })),
  )
}

function sameKeys(
  left: TemplateFieldDefinition[],
  right: TemplateFieldDefinition[],
): boolean {
  const leftKeys = new Set(left.map((field) => field.key))
  return (
    leftKeys.size === right.length &&
    right.every((field) => leftKeys.has(field.key))
  )
}

/**
 * Corpo da nova versão: o DOCX publicado é mantido (a API não confere os campos dele);
 * o HTML é mantido se as chaves não mudaram, senão é gerado a partir dos campos.
 */
function nextVersionInput(
  name: string,
  fields: TemplateFieldDefinition[],
  current: TemplateDetail["current_version"],
): TemplateVersionInput {
  if (current.body_format === "DOCX" && current.docx_base64) {
    return {
      fields_schema: fields,
      body_format: "DOCX",
      docx_base64: current.docx_base64,
    }
  }
  if (current.body_content && sameKeys(current.fields_schema, fields)) {
    return {
      fields_schema: fields,
      body_format: "HTML",
      body_content: current.body_content,
    }
  }
  return {
    fields_schema: fields,
    body_format: "HTML",
    body_content: buildHtmlBody(name, fields),
  }
}

export async function fetchApiTemplates(
  includeInactive: boolean,
): Promise<Template[]> {
  const templates: Template[] = []
  for (let page = 1; ; page += 1) {
    const response = await docflowTypedApi.templates.listTemplates({
      include_inactive: includeInactive,
      page,
      page_size: TEMPLATES_PAGE_SIZE,
    })
    templates.push(...response.items.map(mapApiTemplate))
    if (page >= response.total_pages || response.items.length === 0) break
  }
  return templates
}

/** Histórico completo de versões, da mais antiga para a atual (como no mock). */
export async function fetchApiTemplateVersions(
  templateId: string,
): Promise<TemplateVersion[]> {
  const versions: TemplateVersion[] = []
  for (let page = 1; ; page += 1) {
    const response = await docflowTypedApi.templates.listVersions(templateId, {
      page,
      page_size: TEMPLATES_PAGE_SIZE,
    })
    versions.push(...response.items.map(mapApiVersion))
    if (page >= response.total_pages || response.items.length === 0) break
  }
  return versions.sort((a, b) => a.versionNumber - b.versionNumber)
}

interface SavedTemplate {
  kind: "created" | "metadata" | "unchanged"
  template: Template
}

interface PublishedTemplateVersion {
  kind: "published"
  template: Template
  versionNumber: number
}

export type SaveApiTemplateResult = SavedTemplate | PublishedTemplateVersion

/**
 * Cria o modelo (v1) ou, na edição, atualiza os metadados por `PATCH` e publica uma
 * nova versão imutável só quando os campos mudaram (RN-12).
 */
export async function saveApiTemplate(
  input: SaveTemplateInput,
): Promise<SaveApiTemplateResult> {
  const fields = input.fields.map(toApiField)
  const name = input.name.trim()
  const category = categoryCode(input.type)
  const description = input.description.trim() || null

  if (!input.id) {
    const created = await docflowTypedApi.templates.createTemplate({
      name,
      category,
      description,
      fields_schema: fields,
      body_format: "HTML",
      body_content: buildHtmlBody(name, fields),
    })
    return { kind: "created", template: mapApiTemplate(created) }
  }

  const templateId = input.id
  let detail = await docflowTypedApi.templates.getTemplate(templateId)
  if (detail.is_system_default) {
    throw new Error("Modelos padrão do sistema são somente leitura.")
  }

  const metadataChanged =
    detail.name !== name ||
    detail.category !== category ||
    (detail.description ?? null) !== description
  if (metadataChanged) {
    detail = await docflowTypedApi.templates.updateTemplate(templateId, {
      name,
      category,
      description,
    })
  }

  const fieldsChanged =
    normalizeFields(detail.current_version.fields_schema) !==
    normalizeFields(fields)
  if (!fieldsChanged) {
    return {
      kind: metadataChanged ? "metadata" : "unchanged",
      template: mapApiTemplate(detail),
    }
  }

  const version = await docflowTypedApi.templates.publishVersion(
    templateId,
    nextVersionInput(name, fields, detail.current_version),
  )
  return {
    kind: "published",
    versionNumber: version.version_number,
    template: {
      ...mapApiTemplate(detail),
      currentVersion: version.version_number,
    },
  }
}

/**
 * Ativa por `PATCH is_active=true`; desativa pelo `DELETE`, que na API é a exclusão
 * lógica do modelo (versões e referências históricas são preservadas).
 */
export async function toggleApiTemplateStatus(
  template: Template,
): Promise<Template> {
  if (template.isSystemDefault) {
    throw new Error("Modelos padrão do sistema são somente leitura.")
  }
  if ((template.status ?? "Ativo") === "Ativo") {
    await docflowTypedApi.templates.deactivateTemplate(template.id)
    return { ...template, status: "Inativo" }
  }
  const detail = await docflowTypedApi.templates.updateTemplate(template.id, {
    is_active: true,
  })
  return mapApiTemplate(detail)
}
