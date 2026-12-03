import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import { QueryClient, QueryClientProvider } from "@/lib/query"
import type { Institution } from "@/lib/types"
import { ApiInstitutionPage } from "@/modules/admin/ApiAdminPages"

interface RecordedCall {
  method: string
  url: string
  body?: unknown
}

const demoInstitution: Institution = {
  id: "22222222-2222-4222-8222-222222222222",
  name: "Escola Municipal Horizonte",
  type: "Escola",
  cnpj: "12.345.678/0001-90",
  email: "contato@horizonte.edu.br",
  phone: "(11) 3333-4444",
  address: "Rua das Flores, 100",
}

const subjectUserId = "33333333-3333-4333-8333-333333333333"

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  })
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe("FE-16: Configurações de retenção e privacidade (LGPD) integradas à API", () => {
  it("atualiza retenção, valida limites e processa solicitações LGPD de exportação e anonimização", async () => {
    const user = userEvent.setup()
    const notify = vi.fn()
    const onInstitutionSaved = vi.fn()

    let retentionDays = 90
    const calls: RecordedCall[] = []

    const makeInstitutionDetail = () => ({
      id: demoInstitution.id,
      name: demoInstitution.name,
      institution_type: "ESCOLA",
      cnpj: demoInstitution.cnpj,
      email: demoInstitution.email,
      phone: demoInstitution.phone,
      address: demoInstitution.address,
      ai_processing_enabled: true,
      allow_author_self_approval: false,
      retention_days: retentionDays,
      quota_transcription_minutes: null,
      quota_llm_tokens: null,
      quota_storage_bytes: null,
      created_at: "2026-01-01T10:00:00Z",
      usage: null,
    })

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString()
      const method = (init?.method ?? "GET").toUpperCase()
      const body =
        typeof init?.body === "string" ? JSON.parse(init.body) : undefined
      calls.push({ method, url, body })

      if (method === "GET" && url.endsWith("/api/v1/institution")) {
        return jsonResponse(makeInstitutionDetail())
      }

      if (method === "GET" && url.includes("/api/v1/users")) {
        return jsonResponse({
          items: [
            {
              id: subjectUserId,
              institution_id: demoInstitution.id,
              name: "Carlos Eduardo",
              email: "carlos@horizonte.edu.br",
              role: "EMPLOYEE",
              status: "ACTIVE",
              created_at: "2026-01-10T10:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 100,
          total_pages: 1,
        })
      }

      if (method === "PATCH" && url.endsWith("/api/v1/institution")) {
        if (typeof body?.retention_days === "number") {
          retentionDays = body.retention_days
        }
        return jsonResponse(makeInstitutionDetail())
      }

      if (
        method === "POST" &&
        url.endsWith("/api/v1/lgpd/data-subject-requests")
      ) {
        if (body.request_type === "EXPORT") {
          return jsonResponse({
            request_type: "EXPORT",
            subject_user_id: body.subject_user_id,
            processed_at: "2026-05-10T15:00:00Z",
            export: {
              user: {
                id: subjectUserId,
                name: "Carlos Eduardo",
                email: "carlos@horizonte.edu.br",
                role: "EMPLOYEE",
                status: "ACTIVE",
                created_at: "2026-01-10T10:00:00Z",
              },
              media: [
                {
                  id: "m-1",
                  filename: "reuniao.mp4",
                  status: "READY",
                  size_bytes: 1024,
                  created_at: "2026-02-01T10:00:00Z",
                },
              ],
              shared_media_ids: [],
              documents: [
                {
                  id: "d-1",
                  title: "Ata 01",
                  status: "APPROVED",
                  current_version_number: 2,
                  created_at: "2026-02-02T10:00:00Z",
                  updated_at: "2026-02-02T11:00:00Z",
                },
              ],
              document_versions: [],
              transcript_edits: [],
              jobs: [],
              templates: [],
              audit_events: [],
            },
            erasure: null,
          })
        }
        return jsonResponse({
          request_type: "DELETE",
          subject_user_id: body.subject_user_id,
          processed_at: "2026-05-10T15:10:00Z",
          export: null,
          erasure: {
            anonymized_at: "2026-05-10T15:10:00Z",
            already_anonymized: false,
            media_shares_removed: 2,
            retained: ["documents", "audit_logs"],
          },
        })
      }

      return jsonResponse({ detail: `Rota não mockada: ${method} ${url}` }, 404)
    })

    const queryClient = new QueryClient()
    render(
      <QueryClientProvider client={queryClient}>
        <ApiInstitutionPage
          institution={demoInstitution}
          isAdmin
          notify={notify}
          onInstitutionSaved={onInstitutionSaved}
        />
      </QueryClientProvider>,
    )

    await screen.findByText(/prazo atual: 90 dias/i)

    // Validação de limite mínimo (< 7)
    const retentionField = screen.getByLabelText(/prazo de retenção \(dias\)/i)
    await user.clear(retentionField)
    await user.type(retentionField, "3")
    await user.click(screen.getByRole("button", { name: /salvar retenção/i }))
    expect(screen.getByRole("alert")).toHaveTextContent(/entre 7 e 3650 dias/i)

    // Atualiza retenção para 180 dias
    await user.clear(retentionField)
    await user.type(retentionField, "180")
    await user.click(screen.getByRole("button", { name: /salvar retenção/i }))
    await screen.findByText(/prazo atual: 180 dias/i)

    const patchRetentionCall = calls.find(
      (c) => c.method === "PATCH" && c.url.endsWith("/api/v1/institution"),
    )
    expect(patchRetentionCall?.body).toEqual({ retention_days: 180 })

    // Solicitação LGPD: EXPORT
    await screen.findByRole("option", { name: /carlos eduardo/i })
    await user.click(
      screen.getByRole("button", { name: /gerar exportação lgpd/i }),
    )
    await screen.findByText(/pacote de exportação gerado em/i)
    expect(
      screen.getByRole("button", { name: /baixar pacote json/i }),
    ).toBeInTheDocument()

    // Solicitação LGPD: DELETE exige confirmação
    await user.selectOptions(
      screen.getByLabelText(/tipo de solicitação/i),
      "DELETE",
    )
    await user.click(
      screen.getByRole("button", { name: /executar anonimização lgpd/i }),
    )
    expect(screen.getByRole("alert")).toHaveTextContent(
      /marque a confirmação de ciência/i,
    )

    await user.click(
      screen.getByRole("checkbox", {
        name: /confirmo ciência de que a anonimização é irreversível/i,
      }),
    )
    await user.click(
      screen.getByRole("button", { name: /executar anonimização lgpd/i }),
    )
    await screen.findByText(/comprovante de anonimização/i)
    expect(
      screen.getByText(/compartilhamentos de mídia removidos: 2/i),
    ).toBeInTheDocument()

    await waitFor(() => {
      const deleteCall = calls.find(
        (c) =>
          c.method === "POST" &&
          c.url.endsWith("/api/v1/lgpd/data-subject-requests") &&
          (c.body as { request_type?: string } | undefined)?.request_type ===
            "DELETE",
      )
      expect(deleteCall?.body).toEqual({
        request_type: "DELETE",
        subject_user_id: subjectUserId,
      })
    })
  })
})
