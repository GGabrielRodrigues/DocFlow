import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { DocumentItem, User } from "@/lib/types"
import { ApiValidationsPage } from "@/modules/documents/ApiValidationsPage"
import { DocumentEditorPanel } from "@/modules/documents/DocumentEditorPanel"
import { ValidationsPage } from "@/modules/documents/ValidationsPage"

interface RecordedCall {
  method: string
  url: string
  body?: unknown
}

const currentUser: User = {
  id: "11111111-1111-4111-8111-111111111111",
  institutionId: "22222222-2222-4222-8222-222222222222",
  name: "Marina Silva",
  email: "marina@instituicao.org",
  role: "Funcionário",
  status: "Ativo",
}

const otherAuthor: User = {
  id: "33333333-3333-4333-8333-333333333333",
  institutionId: currentUser.institutionId,
  name: "Carlos Eduardo",
  email: "carlos@instituicao.org",
  role: "Funcionário",
  status: "Ativo",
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

describe("FE-14: Fluxo de validação e exportação (API real)", () => {
  it("respeita política de autoaprovação, exporta PDF via polling, devolve com justificativa e aprova", async () => {
    const user = userEvent.setup()
    const onNotify = vi.fn()
    const ownDocId = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    const teamDocId = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    const exportJobId = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"

    const calls: RecordedCall[] = []
    let exportPollCount = 0

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString()
      const method = (init?.method ?? "GET").toUpperCase()
      const body =
        typeof init?.body === "string" ? JSON.parse(init.body) : undefined
      calls.push({ method, url, body })

      if (
        method === "GET" &&
        url.includes("/api/v1/documents/pending-validation")
      ) {
        return jsonResponse({
          items: [
            {
              id: ownDocId,
              title: "Ata própria da Marina",
              status: "IN_VALIDATION",
              current_version_number: 2,
              author_id: currentUser.id,
              template_version_id: null,
              created_at: "2026-05-10T14:00:00Z",
              updated_at: "2026-05-10T15:00:00Z",
            },
            {
              id: teamDocId,
              title: "Ofício de Prestação de Contas",
              status: "IN_VALIDATION",
              current_version_number: 3,
              author_id: otherAuthor.id,
              template_version_id: null,
              created_at: "2026-05-10T14:00:00Z",
              updated_at: "2026-05-10T15:30:00Z",
            },
          ],
          total: 2,
          page: 1,
          page_size: 100,
          total_pages: 1,
        })
      }

      if (
        method === "GET" &&
        url.endsWith("/api/v1/institutions/document-approval-policy")
      ) {
        return jsonResponse({
          institution_id: currentUser.institutionId,
          allow_author_self_approval: false,
        })
      }

      if (
        method === "POST" &&
        url.endsWith(`/api/v1/documents/${teamDocId}/exports`)
      ) {
        return jsonResponse(
          {
            job_id: exportJobId,
            document_id: teamDocId,
            state: "QUEUED",
            progress: 0,
            version_number: 3,
            format: "PDF",
            download_url: null,
            expires_in: null,
            error: null,
          },
          202,
        )
      }

      if (
        method === "GET" &&
        url.endsWith(`/api/v1/documents/${teamDocId}/exports/${exportJobId}`)
      ) {
        exportPollCount += 1
        return jsonResponse({
          job_id: exportJobId,
          document_id: teamDocId,
          state: exportPollCount >= 1 ? "COMPLETED" : "PROCESSING",
          progress: 100,
          version_number: 3,
          format: "PDF",
          download_url: "https://storage.local/exports/oficio-v3.pdf",
          expires_in: 300,
          error: null,
        })
      }

      if (
        method === "POST" &&
        url.endsWith(`/api/v1/documents/${teamDocId}/return`)
      ) {
        return jsonResponse({
          id: teamDocId,
          title: "Ofício de Prestação de Contas",
          status: "RETURNED",
          current_version_number: 3,
          author_id: otherAuthor.id,
          template_version_id: null,
          created_at: "2026-05-10T14:00:00Z",
          updated_at: "2026-05-10T16:00:00Z",
          institution_id: currentUser.institutionId,
          current_version: {
            id: "ver-3",
            document_id: teamDocId,
            version_number: 3,
            title: "Ofício de Prestação de Contas",
            sections: {},
            extracted_fields: {},
            status: "RETURNED",
            change_type: "EDITED",
            change_note: null,
            restored_from_version_number: null,
            llm_provider: null,
            llm_model: null,
            llm_input_tokens: null,
            llm_output_tokens: null,
            editor_id: currentUser.id,
            created_at: "2026-05-10T16:00:00Z",
          },
        })
      }

      if (
        method === "POST" &&
        url.endsWith(`/api/v1/documents/${teamDocId}/approve`)
      ) {
        return jsonResponse({
          id: teamDocId,
          title: "Ofício de Prestação de Contas",
          status: "APPROVED",
          current_version_number: 3,
          author_id: otherAuthor.id,
          template_version_id: null,
          created_at: "2026-05-10T14:00:00Z",
          updated_at: "2026-05-10T16:05:00Z",
          institution_id: currentUser.institutionId,
          current_version: {
            id: "ver-3",
            document_id: teamDocId,
            version_number: 3,
            title: "Ofício de Prestação de Contas",
            sections: {},
            extracted_fields: {},
            status: "APPROVED",
            change_type: "EDITED",
            change_note: null,
            restored_from_version_number: null,
            llm_provider: null,
            llm_model: null,
            llm_input_tokens: null,
            llm_output_tokens: null,
            editor_id: currentUser.id,
            created_at: "2026-05-10T16:05:00Z",
          },
        })
      }

      return jsonResponse({ detail: `Rota não mockada: ${method} ${url}` }, 404)
    })

    const queryClient = new QueryClient()
    render(
      <QueryClientProvider client={queryClient}>
        <ApiValidationsPage
          currentUser={currentUser}
          users={[currentUser, otherAuthor]}
          isAdmin={false}
          onNotify={onNotify}
          exportPollIntervalMs={5}
        />
      </QueryClientProvider>,
    )

    await screen.findByText(/ata própria da marina/i)
    await screen.findByText(/política da instituição impede autoaprovação/i)

    const approveButtons = screen.getAllByRole("button", { name: /^aprovar$/i })
    expect(approveButtons[0]).toBeDisabled()
    expect(approveButtons[1]).not.toBeDisabled()

    // Exportar PDF do documento do colega
    const exportPdfButtons = screen.getAllByRole("button", {
      name: /exportar pdf/i,
    })
    await user.click(exportPdfButtons[1]!)
    await waitFor(() => {
      expect(onNotify).toHaveBeenCalledWith(
        expect.stringMatching(/exportação concluída:.*\.pdf/i),
      )
    })

    // Devolver exige justificativa
    const returnButtons = screen.getAllByRole("button", { name: /^devolver$/i })
    await user.click(returnButtons[1]!)
    await user.click(
      screen.getByRole("button", { name: /confirmar devolução/i }),
    )
    expect(screen.getByRole("alert")).toHaveTextContent(
      /informe uma justificativa clara/i,
    )

    await user.type(
      screen.getByLabelText(/justificativa da devolução/i),
      "Ajustar o total das despesas do trimestre.",
    )
    await user.click(
      screen.getByRole("button", { name: /confirmar devolução/i }),
    )
    await waitFor(() => {
      expect(onNotify).toHaveBeenCalledWith(
        "Documento devolvido com justificativa.",
      )
    })

    const returnCall = calls.find((c) =>
      c.url.endsWith(`/api/v1/documents/${teamDocId}/return`),
    )
    expect(returnCall?.body).toEqual({
      expected_version_number: 3,
      justification: "Ajustar o total das despesas do trimestre.",
    })

    // Aprovar o documento do colega (mesmo sendo Funcionário ativo)
    const freshApproveButtons = screen.getAllByRole("button", {
      name: /^aprovar$/i,
    })
    await user.click(freshApproveButtons[1]!)
    await waitFor(() => {
      expect(onNotify).toHaveBeenCalledWith("Documento aprovado com sucesso.")
    })

    const approveCall = calls.find((c) =>
      c.url.endsWith(`/api/v1/documents/${teamDocId}/approve`),
    )
    expect(approveCall?.body).toEqual({ expected_version_number: 3 })
  })
})

describe("FE-14: Mensagens claras de bloqueio por campos obrigatórios pendentes", () => {
  it("bloqueia aprovação na fila e envio para validação no editor quando há campos pendentes", async () => {
    const user = userEvent.setup()
    const update = vi.fn()
    const onSubmitForValidation = vi.fn()

    const docWithPending: DocumentItem = {
      id: "doc-pending",
      institutionId: currentUser.institutionId,
      title: "Ata incompleta",
      type: "Ata",
      content: "Conteúdo parcial",
      status: "Em validação",
      authorId: otherAuthor.id,
      updatedAt: "2026-05-10T15:00:00Z",
      extractedFields: [
        {
          key: "data_reuniao",
          label: "Data da reunião",
          format: "Data",
          required: true,
          value: "",
          status: "Pendente",
          confidence: null,
        },
      ],
    }

    const { unmount } = render(
      <ValidationsPage
        documents={[docWithPending]}
        users={[currentUser, otherAuthor]}
        isAdmin
        currentUser={currentUser}
        update={update}
      />,
    )

    await user.click(screen.getByRole("button", { name: /^aprovar$/i }))
    expect(screen.getByRole("alert")).toHaveTextContent(
      /campos obrigatórios pendentes: data da reunião/i,
    )
    expect(update).not.toHaveBeenCalled()
    unmount()

    render(
      <DocumentEditorPanel
        document={{
          id: "doc-draft",
          title: "Ata em rascunho",
          status: "Rascunho",
          versionNumber: 1,
          sections: { pauta: "Pauta inicial" },
          updatedAt: "2026-05-10T15:00:00Z",
          pendingRequiredFields: ["Data da reunião"],
        }}
        versions={[]}
        onBack={vi.fn()}
        onSave={vi.fn()}
        onRegenerateSection={vi.fn()}
        onRunReview={vi.fn()}
        onApplySuggestion={vi.fn()}
        onCompareVersions={vi.fn()}
        onRestoreVersion={vi.fn()}
        onSubmitForValidation={onSubmitForValidation}
      />,
    )

    await user.click(
      screen.getByRole("button", { name: /enviar para validação/i }),
    )
    expect(screen.getByRole("alert")).toHaveTextContent(
      /complete os campos obrigatórios pendentes antes de enviar para validação: data da reunião/i,
    )
    expect(onSubmitForValidation).not.toHaveBeenCalled()
  })
})
