import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { ApiProblemError, setAccessToken } from "@/lib/http-client"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { Template } from "@/lib/types"
import { TemplatesPage } from "@/modules/templates/TemplatesPage"
import {
  API_FIELD_FORMATS,
  buildHtmlBody,
  fetchApiTemplateVersions,
  fetchApiTemplates,
  mapApiTemplate,
  saveApiTemplate,
  toApiField,
  toggleApiTemplateStatus,
} from "@/modules/templates/templates-api"

const TEMPLATE_ID = "11111111-1111-4111-8111-111111111111"

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json", "x-request-id": "req-tpl" },
  })
}

function pathOf(input: RequestInfo | URL): string {
  return new URL(String(input)).pathname
}

function listItem(overrides: Record<string, unknown> = {}) {
  return {
    id: TEMPLATE_ID,
    institution_id: "inst-1",
    name: "Ata do conselho",
    category: "ATA",
    description: "Reuniões do conselho escolar.",
    is_system_default: false,
    is_active: true,
    current_version_number: 1,
    created_at: "2026-12-01T10:00:00Z",
    updated_at: "2026-12-01T10:00:00Z",
    ...overrides,
  }
}

const V1_FIELDS = [
  {
    key: "data_reuniao",
    label: "Data da reunião",
    type: "date",
    required: true,
  },
  {
    key: "participantes",
    label: "Participantes",
    type: "list",
    required: true,
    description: "Nomes completos",
    validation: { min_items: 1 },
  },
]

function detail(overrides: Record<string, unknown> = {}) {
  return {
    ...listItem(),
    system_key: null,
    current_version: {
      id: "ver-1",
      template_id: TEMPLATE_ID,
      version_number: 1,
      fields_schema: V1_FIELDS,
      body_format: "HTML",
      body_content: "<p>{{ data_reuniao }}</p>",
      docx_base64: null,
      published_by_id: "user-1",
      created_at: "2026-12-01T10:00:00Z",
    },
    ...overrides,
  }
}

interface RecordedCall {
  method: string
  path: string
  body?: unknown
}

function bodyOf(init?: RequestInit): Record<string, unknown> {
  return JSON.parse(String(init?.body)) as Record<string, unknown>
}

describe("Biblioteca de modelos pela API (FE-21)", () => {
  afterEach(() => {
    vi.restoreAllMocks()
    setAccessToken(null)
  })

  it("mapeia categorias, status e modelos padrão do sistema", () => {
    expect(mapApiTemplate(listItem())).toMatchObject({
      type: "Ata",
      status: "Ativo",
      currentVersion: 1,
      isSystemDefault: false,
    })
    expect(
      mapApiTemplate(
        listItem({
          category: "MEMORANDO",
          institution_id: null,
          is_system_default: true,
          is_active: false,
          description: null,
        }),
      ),
    ).toMatchObject({
      type: "Memorando",
      institutionId: "",
      status: "Inativo",
      isSystemDefault: true,
      description: "",
    })
    expect(
      mapApiTemplate(listItem({ category: "PRESTACAO_CONTAS" })).type,
    ).toBe("Prestação de contas")
    // Categoria livre criada pela instituição é exibida como veio.
    expect(mapApiTemplate(listItem({ category: "RELATORIO" })).type).toBe(
      "RELATORIO",
    )
  })

  it("lista todas as páginas, pedindo inativos só para administradores", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async (input) => {
        const url = new URL(String(input))
        const page = Number(url.searchParams.get("page"))
        return json({
          items: [listItem({ id: `tpl-${page}`, name: `Modelo ${page}` })],
          total: 2,
          page,
          page_size: 100,
          total_pages: 2,
        })
      })

    const templates = await fetchApiTemplates(true)

    expect(templates.map((item) => item.id)).toEqual(["tpl-1", "tpl-2"])
    const firstUrl = new URL(String(fetchSpy.mock.calls[0][0]))
    expect(firstUrl.pathname).toBe("/api/v1/templates")
    expect(firstUrl.searchParams.get("include_inactive")).toBe("true")
    expect(firstUrl.searchParams.get("page_size")).toBe("100")
  })

  it("carrega o histórico de versões em ordem crescente com campos tipados", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      expect(pathOf(input)).toBe(`/api/v1/templates/${TEMPLATE_ID}/versions`)
      return json({
        template_id: TEMPLATE_ID,
        current_version_number: 2,
        items: [2, 1].map((version_number) => ({
          id: `ver-${version_number}`,
          template_id: TEMPLATE_ID,
          version_number,
          fields_schema: V1_FIELDS,
          body_format: "HTML",
          published_by_id: null,
          created_at: `2026-12-0${version_number}T10:00:00Z`,
        })),
        total: 2,
        page: 1,
        page_size: 100,
        total_pages: 1,
      })
    })

    const versions = await fetchApiTemplateVersions(TEMPLATE_ID)

    expect(versions.map((item) => item.versionNumber)).toEqual([1, 2])
    expect(versions[0].changeNote).toBe("Versão inicial (HTML)")
    expect(versions[0].fields[1]).toMatchObject({
      key: "participantes",
      format: "Lista",
      required: true,
      hint: "Nomes completos",
      validation: { min_items: 1 },
    })
  })

  it("cria o modelo com categoria da API e corpo HTML gerado a partir dos campos", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockImplementation(async () =>
        json(detail({ name: "Ata <Conselho>" }), 201),
      )

    const result = await saveApiTemplate({
      name: " Ata <Conselho> ",
      type: "Prestação de contas",
      description: "",
      fields: [
        {
          id: "f1",
          key: "pauta",
          label: "Pauta",
          format: "Texto",
          required: true,
        },
        {
          id: "f2",
          key: "presentes",
          label: "Presentes",
          format: "Lista",
          required: false,
        },
      ],
    })

    expect(result.kind).toBe("created")
    const [input, init] = fetchSpy.mock.calls[0]
    expect(pathOf(input)).toBe("/api/v1/templates")
    expect(init?.method).toBe("POST")
    const body = bodyOf(init)
    expect(body).toMatchObject({
      name: "Ata <Conselho>",
      category: "PRESTACAO_CONTAS",
      description: null,
      body_format: "HTML",
      fields_schema: [
        { key: "pauta", type: "text", required: true, validation: {} },
        { key: "presentes", type: "list", required: false, validation: {} },
      ],
    })
    expect(body.body_content).toBe(
      "<h1>Ata &lt;Conselho&gt;</h1><h2>Pauta</h2><p>{{ pauta }}</p>" +
        "{% if presentes %}<h2>Presentes</h2><ul>{% for item in presentes %}" +
        "<li>{{ item }}</li>{% endfor %}</ul>{% endif %}",
    )
  })

  it("escapa chaves do texto para não gerar sintaxe Jinja", () => {
    expect(
      buildHtmlBody("Modelo {{ x }}", [
        { key: "a", label: "{% if %}", type: "text", required: true },
      ]),
    ).toBe(
      "<h1>Modelo &#123;&#123; x &#125;&#125;</h1><h2>&#123;% if %&#125;</h2><p>{{ a }}</p>",
    )
  })

  it("descarta regras de validação incompatíveis quando o formato do campo muda", () => {
    expect(
      toApiField({
        id: "f",
        key: "participantes",
        label: "Participantes",
        format: "Texto",
        required: true,
        validation: { min_items: 1, max_length: 200 },
      }),
    ).toEqual({
      key: "participantes",
      label: "Participantes",
      type: "text",
      required: true,
      validation: { max_length: 200 },
    })
    expect(API_FIELD_FORMATS).toEqual(["Texto", "Data", "Lista"])
  })

  it("na edição, atualiza metadados por PATCH e publica versão reaproveitando o corpo", async () => {
    const calls: RecordedCall[] = []
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const method = init?.method ?? "GET"
      const path = pathOf(input)
      calls.push({
        method,
        path,
        body: init?.body ? bodyOf(init) : undefined,
      })
      if (method === "GET") return json(detail())
      if (method === "PATCH") return json(detail({ name: "Ata renomeada" }))
      if (method === "POST") {
        return json({ ...detail().current_version, version_number: 2 }, 201)
      }
      throw new Error(`rota inesperada ${method} ${path}`)
    })

    const result = await saveApiTemplate({
      id: TEMPLATE_ID,
      name: "Ata renomeada",
      type: "Ata",
      description: "Reuniões do conselho escolar.",
      fields: [
        {
          id: "fld-data_reuniao",
          key: "data_reuniao",
          label: "Data da reunião",
          format: "Data",
          required: false,
        },
        {
          id: "fld-participantes",
          key: "participantes",
          label: "Participantes",
          format: "Lista",
          required: true,
          hint: "Nomes completos",
          validation: { min_items: 1 },
        },
      ],
    })

    expect(result).toMatchObject({ kind: "published", versionNumber: 2 })
    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      `GET /api/v1/templates/${TEMPLATE_ID}`,
      `PATCH /api/v1/templates/${TEMPLATE_ID}`,
      `POST /api/v1/templates/${TEMPLATE_ID}/versions`,
    ])
    expect(calls[1].body).toEqual({
      name: "Ata renomeada",
      category: "ATA",
      description: "Reuniões do conselho escolar.",
    })
    // Mesmas chaves: o corpo publicado é mantido.
    expect(calls[2].body).toMatchObject({
      body_format: "HTML",
      body_content: "<p>{{ data_reuniao }}</p>",
    })
  })

  it("não publica versão quando os campos não mudaram e gera corpo novo quando as chaves mudam", async () => {
    const methods: string[] = []
    let published: Record<string, unknown> | undefined
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) => {
      methods.push(init?.method ?? "GET")
      if (init?.method === "POST") {
        published = bodyOf(init)
        return json({ ...detail().current_version, version_number: 2 }, 201)
      }
      return json(detail())
    })
    const unchangedFields = [
      {
        id: "a",
        key: "data_reuniao",
        label: "Data da reunião",
        format: "Data" as const,
        required: true,
      },
      {
        id: "b",
        key: "participantes",
        label: "Participantes",
        format: "Lista" as const,
        required: true,
        hint: "Nomes completos",
        validation: { min_items: 1 },
      },
    ]
    const base = {
      id: TEMPLATE_ID,
      name: "Ata do conselho",
      type: "Ata",
      description: "Reuniões do conselho escolar.",
    }

    expect(
      (await saveApiTemplate({ ...base, fields: unchangedFields })).kind,
    ).toBe("unchanged")
    expect(methods).toEqual(["GET"])

    await saveApiTemplate({
      ...base,
      fields: [
        ...unchangedFields,
        {
          id: "c",
          key: "pauta",
          label: "Pauta",
          format: "Texto",
          required: true,
        },
      ],
    })
    expect(published?.body_content).toContain("{{ pauta }}")
    expect(published?.body_content).not.toBe("<p>{{ data_reuniao }}</p>")
  })

  it("desativa por DELETE (exclusão lógica) e reativa por PATCH is_active", async () => {
    const calls: string[] = []
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push(`${init?.method} ${pathOf(input)}`)
      if (init?.method === "DELETE") return new Response(null, { status: 204 })
      expect(bodyOf(init)).toEqual({ is_active: true })
      return json(detail())
    })
    const template = mapApiTemplate(listItem())

    const deactivated = await toggleApiTemplateStatus(template)
    expect(deactivated.status).toBe("Inativo")
    const activated = await toggleApiTemplateStatus(deactivated)
    expect(activated.status).toBe("Ativo")
    expect(calls).toEqual([
      `DELETE /api/v1/templates/${TEMPLATE_ID}`,
      `PATCH /api/v1/templates/${TEMPLATE_ID}`,
    ])
  })

  it("trata modelos padrão do sistema como somente leitura sem chamar a API", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch")
    const systemTemplate = mapApiTemplate(
      listItem({ is_system_default: true, institution_id: null }),
    )
    await expect(toggleApiTemplateStatus(systemTemplate)).rejects.toThrow(
      /somente leitura/,
    )
    expect(fetchSpy).not.toHaveBeenCalled()
  })

  it("propaga o conflito de nome como ApiProblemError com request_id", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({ detail: "Já existe um modelo com esse nome na instituição" }, 409),
    )

    const error = await saveApiTemplate({
      name: "Ata",
      type: "Ata",
      description: "x",
      fields: [
        { id: "f", key: "a", label: "A", format: "Texto", required: true },
      ],
    }).catch((err: unknown) => err)

    expect(error).toBeInstanceOf(ApiProblemError)
    expect(error).toMatchObject({
      status: 409,
      requestId: "req-tpl",
      detail: "Já existe um modelo com esse nome na instituição",
    })
  })

  it("busca as versões ao pré-visualizar e oculta formatos e nota não suportados pela API", async () => {
    const user = userEvent.setup()
    const loadVersions = vi.fn(async () => [
      {
        versionNumber: 1,
        createdAt: "2026-12-01T10:00:00Z",
        changeNote: "Versão inicial (HTML)",
        fields: [
          {
            id: "fld-pauta",
            key: "pauta",
            label: "Pauta da reunião",
            format: "Texto" as const,
            required: true,
          },
        ],
      },
    ])
    const onSave = vi.fn()
    const templates: Template[] = [
      mapApiTemplate(listItem()),
      mapApiTemplate(
        listItem({
          id: "sys-1",
          name: "Memorando",
          category: "MEMORANDO",
          is_system_default: true,
          institution_id: null,
        }),
      ),
    ]

    render(
      <QueryClientProvider client={new QueryClient()}>
        <TemplatesPage
          templates={templates}
          isAdmin
          onUse={() => undefined}
          onSaveTemplate={onSave}
          onToggleStatus={() => undefined}
          loadVersions={loadVersions}
          fieldFormats={API_FIELD_FORMATS}
          allowChangeNote={false}
        />
      </QueryClientProvider>,
    )

    // Modelo padrão do sistema: sem edição nem ativação.
    expect(
      screen.queryByRole("button", { name: /Editar modelo Memorando/i }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: /Desativar modelo Memorando/i }),
    ).not.toBeInTheDocument()

    const card = screen
      .getByText("Ata do conselho")
      .closest("article") as HTMLElement
    await user.click(
      within(card).getByRole("button", { name: "Pré-visualizar" }),
    )
    const preview = await screen.findByRole("dialog", {
      name: "Ata do conselho",
    })
    expect(
      await within(preview).findByText("Pauta da reunião"),
    ).toBeInTheDocument()
    expect(loadVersions).toHaveBeenCalledWith(TEMPLATE_ID)
    await user.click(within(preview).getByRole("button", { name: "Fechar" }))

    await user.click(
      screen.getByRole("button", { name: /Editar modelo Ata do conselho/i }),
    )
    const form = await screen.findByRole("dialog", {
      name: /publicar v2/i,
    })
    expect(
      within(form).queryByLabelText(/Nota da nova versão/i),
    ).not.toBeInTheDocument()
    const formatOptions = within(form)
      .getAllByRole("option")
      .map((option) => option.textContent)
    expect(formatOptions).not.toContain("Moeda")
    expect(formatOptions).not.toContain("Número")

    // Renomear um campo publicado mantém a chave (estável entre versões).
    const fieldInput = within(form).getByLabelText("Campo 1")
    await user.clear(fieldInput)
    await user.type(fieldInput, "Assuntos")
    await user.click(
      within(form).getByRole("button", { name: /Adicionar campo/i }),
    )
    await user.type(within(form).getByLabelText("Campo 2"), "2º item: in")
    await user.click(
      within(form).getByRole("button", { name: /Publicar versão v2/i }),
    )

    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({
        id: TEMPLATE_ID,
        fields: [
          expect.objectContaining({ key: "pauta", label: "Assuntos" }),
          expect.objectContaining({ key: "campo_2_item_in" }),
        ],
      }),
    )
  })
})
