import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import type { DocumentVersionSummary } from "@/lib/api-schema.gen"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { DocumentItem, User } from "@/lib/types"
import { ApiDocumentsPage } from "@/modules/documents/ApiDocumentsPage"
import { DocumentsPage } from "@/modules/documents/DocumentsPage"

interface RecordedApiCall {
  method: string
  url: string
  body?: unknown
}

const demoUser: User = {
  id: "11111111-1111-4111-8111-111111111111",
  institutionId: "22222222-2222-4222-8222-222222222222",
  name: "Marina Silva",
  email: "marina@instituicao.org",
  role: "Administrador da instituição",
  status: "Ativo",
}

const mockDoc: DocumentItem = {
  id: "99999999-9999-4999-8999-999999999999",
  institutionId: demoUser.institutionId,
  title: "Ata da Reunião Pedagógica",
  type: "Ata",
  content: "Pauta inicial do segundo semestre.",
  status: "Rascunho",
  authorId: demoUser.id,
  updatedAt: "2026-05-10T15:00:00Z",
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe("FE-13: Editor de documento, versões e revisão automática (API real)", () => {
  it("edita, regenera seção, aplica sugestão da revisão com um clique, compara e restaura versões", async () => {
    const user = userEvent.setup()
    const onNavigate = vi.fn()
    const onNotify = vi.fn()
    const docId = mockDoc.id

    let currentVersion = 1
    let currentTitle = "Ata da Reunião Pedagógica"
    let currentSections: Record<string, string> = {
      pauta: "Discussão do calendário escolar.",
      encaminhamentos: "Enviar plano de aulas até sexta.",
    }

    const versionHistory: DocumentVersionSummary[] = [
      {
        id: "ver-1",
        version_number: 1,
        title: currentTitle,
        status: "DRAFT",
        change_type: "GENERATED",
        change_note: null,
        restored_from_version_number: null,
        llm_provider: "fake",
        llm_model: "fake-v1",
        llm_input_tokens: 100,
        llm_output_tokens: 50,
        editor_id: demoUser.id,
        created_at: "2026-05-10T15:00:00Z",
      },
    ]

    const makeDetail = () => ({
      id: docId,
      title: currentTitle,
      status: "DRAFT",
      current_version_number: currentVersion,
      author_id: demoUser.id,
      template_version_id: null,
      created_at: "2026-05-10T15:00:00Z",
      updated_at: "2026-05-10T16:00:00Z",
      institution_id: demoUser.institutionId,
      current_version: {
        id: `ver-${currentVersion}`,
        document_id: docId,
        version_number: currentVersion,
        title: currentTitle,
        sections: { ...currentSections },
        extracted_fields: {},
        status: "DRAFT",
        change_type: "EDITED",
        change_note: null,
        restored_from_version_number: null,
        llm_provider: null,
        llm_model: null,
        llm_input_tokens: null,
        llm_output_tokens: null,
        editor_id: demoUser.id,
        created_at: "2026-05-10T16:00:00Z",
      },
    })

    const calls: RecordedApiCall[] = []

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString()
      const method = (init?.method ?? "GET").toUpperCase()
      const body =
        typeof init?.body === "string" ? JSON.parse(init.body) : undefined
      calls.push({ method, url, body })

      if (method === "GET" && url.includes("/api/v1/documents?")) {
        return jsonResponse({
          items: [
            {
              id: docId,
              title: currentTitle,
              status: "DRAFT",
              current_version_number: currentVersion,
              author_id: demoUser.id,
              template_version_id: null,
              created_at: "2026-05-10T15:00:00Z",
              updated_at: "2026-05-10T16:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 100,
          total_pages: 1,
        })
      }

      if (method === "GET" && url.endsWith(`/api/v1/documents/${docId}`)) {
        return jsonResponse(makeDetail())
      }

      if (
        method === "GET" &&
        url.includes(`/api/v1/documents/${docId}/versions`)
      ) {
        return jsonResponse({
          document_id: docId,
          current_version_number: currentVersion,
          items: [...versionHistory].reverse(),
          total: versionHistory.length,
          page: 1,
          page_size: 100,
          total_pages: 1,
        })
      }

      if (method === "PATCH" && url.endsWith(`/api/v1/documents/${docId}`)) {
        currentVersion += 1
        if (body.title) currentTitle = body.title
        if (body.sections) currentSections = body.sections
        versionHistory.push({
          id: `ver-${currentVersion}`,
          version_number: currentVersion,
          title: currentTitle,
          status: "DRAFT",
          change_type: "EDITED",
          change_note: body.change_note ?? null,
          restored_from_version_number: null,
          llm_provider: null,
          llm_model: null,
          llm_input_tokens: null,
          llm_output_tokens: null,
          editor_id: demoUser.id,
          created_at: "2026-05-10T16:10:00Z",
        })
        return jsonResponse(makeDetail())
      }

      if (
        method === "POST" &&
        url.endsWith(`/api/v1/documents/${docId}/sections/pauta/regenerate`)
      ) {
        currentVersion += 1
        currentSections = {
          ...currentSections,
          pauta: "Discussão detalhada do calendário escolar do 2º semestre.",
        }
        versionHistory.push({
          id: `ver-${currentVersion}`,
          version_number: currentVersion,
          title: currentTitle,
          status: "DRAFT",
          change_type: "SECTION_REGENERATED",
          change_note: "Seção pauta regenerada",
          restored_from_version_number: null,
          llm_provider: "fake",
          llm_model: "fake-v1",
          llm_input_tokens: 90,
          llm_output_tokens: 45,
          editor_id: demoUser.id,
          created_at: "2026-05-10T16:20:00Z",
        })
        return jsonResponse(makeDetail())
      }

      if (
        method === "POST" &&
        url.endsWith(`/api/v1/documents/${docId}/review`)
      ) {
        return jsonResponse({
          document_id: docId,
          version_number: currentVersion,
          summary: "Encontrada 1 sugestão de padronização nos encaminhamentos.",
          findings: [
            {
              category: "ORTHOGRAPHY",
              severity: "MEDIUM",
              location: "encaminhamentos",
              issue: "Falta especificar a data exata da sexta-feira.",
              suggestion:
                "Enviar o plano de aulas revisado até sexta-feira, 22/05/2026.",
              evidence: "Enviar plano de aulas até sexta.",
            },
          ],
        })
      }

      if (method === "GET" && url.includes(`/api/v1/documents/${docId}/diff`)) {
        return jsonResponse({
          document_id: docId,
          from_version_number: 3,
          to_version_number: 4,
          title_before: currentTitle,
          title_after: currentTitle,
          title_diff: null,
          changed_sections: {
            encaminhamentos: {
              before: "Enviar plano de aulas até sexta.",
              after:
                "Enviar o plano de aulas revisado até sexta-feira, 22/05/2026.",
              unified_diff:
                "-Enviar plano de aulas até sexta.\n+Enviar o plano de aulas revisado até sexta-feira, 22/05/2026.",
            },
          },
        })
      }

      if (
        method === "POST" &&
        url.endsWith(`/api/v1/documents/${docId}/restore`)
      ) {
        currentVersion += 1
        currentSections = {
          pauta: "Discussão do calendário escolar.",
          encaminhamentos: "Enviar plano de aulas até sexta.",
        }
        versionHistory.push({
          id: `ver-${currentVersion}`,
          version_number: currentVersion,
          title: currentTitle,
          status: "DRAFT",
          change_type: "RESTORED",
          change_note: body.change_note ?? null,
          restored_from_version_number: body.source_version_number,
          llm_provider: null,
          llm_model: null,
          llm_input_tokens: null,
          llm_output_tokens: null,
          editor_id: demoUser.id,
          created_at: "2026-05-10T16:30:00Z",
        })
        return jsonResponse(makeDetail())
      }

      return jsonResponse({ detail: `Rota não mockada: ${method} ${url}` }, 404)
    })

    const queryClient = new QueryClient()
    render(
      <QueryClientProvider client={queryClient}>
        <ApiDocumentsPage
          currentUser={demoUser}
          users={[demoUser]}
          onNavigate={onNavigate}
          onNotify={onNotify}
        />
      </QueryClientProvider>,
    )

    // Abre o editor a partir da listagem da API
    const openBtn = await screen.findByRole("button", {
      name: /abrir editor/i,
    })
    await user.click(openBtn)

    await screen.findByLabelText(/conteúdo da seção pauta/i)

    // 1. Edita seção e salva (v1 → v2)
    const pautaInput = screen.getByLabelText(/conteúdo da seção pauta/i)
    await user.clear(pautaInput)
    await user.type(pautaInput, "Pauta atualizada manualmente.")
    await user.click(screen.getByRole("button", { name: /salvar alterações/i }))
    await screen.findByText(/versão v2/i)

    // 2. Regenera seção com instrução (v2 → v3)
    const regenButtons = screen.getAllByRole("button", {
      name: /regenerar seção/i,
    })
    await user.click(regenButtons[0]!)
    await user.type(
      screen.getByLabelText(/instrução opcional para regenerar/i),
      "Detalhar o segundo semestre",
    )
    await user.click(
      screen.getByRole("button", { name: /confirmar regeneração/i }),
    )
    await screen.findByText(/versão v3/i)

    // 3. Revisão automática + aplicar sugestão com 1 clique (v3 → v4)
    await user.click(screen.getByRole("tab", { name: /revisão automática/i }))
    await user.click(
      screen.getByRole("button", { name: /executar revisão automática/i }),
    )
    await screen.findByText(/falta especificar a data exata/i)
    await user.click(screen.getByRole("button", { name: /aplicar sugestão/i }))
    await screen.findByText(/versão v4/i)

    // 4. Histórico de versões: comparar v3 vs v4 e restaurar v1 (v4 → v5)
    await user.click(screen.getByRole("tab", { name: /versões/i }))
    await user.click(screen.getByRole("button", { name: /comparar versões/i }))
    await screen.findByText(/diferenças entre v3 e v4/i)
    expect(
      screen.getByText(/enviar o plano de aulas revisado até sexta-feira/i),
    ).toBeInTheDocument()

    await user.click(screen.getByRole("button", { name: /restaurar v1/i }))
    await waitFor(() => {
      expect(screen.getByText(/versão v5/i)).toBeInTheDocument()
    })

    const restoreCall = calls.find((c) =>
      c.url.endsWith(`/api/v1/documents/${docId}/restore`),
    )
    expect(restoreCall?.body).toMatchObject({
      source_version_number: 1,
      expected_version_number: 4,
    })
  })
})

describe("FE-13: Editor de documento, versões e revisão automática (modo mock)", () => {
  it("permite editar, aplicar revisão automática e restaurar versão em memória", async () => {
    const user = userEvent.setup()

    render(
      <DocumentsPage
        documents={[mockDoc]}
        users={[demoUser]}
        onNavigate={vi.fn()}
      />,
    )

    await user.click(screen.getByRole("button", { name: /abrir editor/i }))
    await user.click(screen.getByRole("tab", { name: /revisão automática/i }))
    await user.click(
      screen.getByRole("button", { name: /executar revisão automática/i }),
    )
    await user.click(screen.getByRole("button", { name: /aplicar sugestão/i }))
    expect(screen.getByText(/versão v2/i)).toBeInTheDocument()

    await user.click(screen.getByRole("tab", { name: /versões/i }))
    await user.click(screen.getByRole("button", { name: /restaurar v1/i }))
    expect(screen.getByText(/versão v3/i)).toBeInTheDocument()
  })
})
