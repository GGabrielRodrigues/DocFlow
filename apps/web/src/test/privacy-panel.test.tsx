import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import type { DataSubjectRequestResponse } from "@/lib/api-schema.gen"
import type { User } from "@/lib/types"
import {
  type InstitutionPrivacyConfig,
  PrivacyPanel,
} from "@/modules/admin/PrivacyPanel"

const ana = { id: "user-ana", name: "Ana", email: "ana@escola.br" } as User
const bruno = {
  id: "user-bruno",
  name: "Bruno",
  email: "bruno@escola.br",
} as User

const exportResult = {
  request_type: "EXPORT",
  subject_user_id: "user-bruno",
  processed_at: "2026-12-03T10:00:00Z",
  export: {
    media: [],
    documents: [],
    document_versions: [],
    templates: [],
    audit_events: [],
  },
} as unknown as DataSubjectRequestResponse

function privacyConfig(
  overrides: Partial<InstitutionPrivacyConfig> = {},
): InstitutionPrivacyConfig {
  return {
    retentionDays: 90,
    teamUsers: [ana, bruno],
    saveRetention: vi.fn().mockResolvedValue(undefined),
    submitDataSubjectRequest: vi.fn().mockResolvedValue(exportResult),
    ...overrides,
  }
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe("PrivacyPanel", () => {
  it("mostra o erro da API quando salvar a retenção falha", async () => {
    const user = userEvent.setup()
    const privacy = privacyConfig({
      saveRetention: vi.fn().mockRejectedValue(new Error("Sem permissão")),
    })
    render(<PrivacyPanel privacy={privacy} isAdmin />)

    await user.click(screen.getByRole("button", { name: "Salvar retenção" }))

    expect(await screen.findByRole("alert")).toHaveTextContent("Sem permissão")
    expect(privacy.saveRetention).toHaveBeenCalledWith(90)
  })

  it("envia a solicitação para o titular escolhido e baixa o pacote JSON", async () => {
    const user = userEvent.setup()
    const privacy = privacyConfig()
    const createObjectURL = vi.fn().mockReturnValue("blob:lgpd")
    const revokeObjectURL = vi.fn()
    vi.stubGlobal(
      "URL",
      Object.assign(URL, { createObjectURL, revokeObjectURL }),
    )
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined)
    render(<PrivacyPanel privacy={privacy} isAdmin />)

    await user.selectOptions(
      screen.getByLabelText("Titular dos dados"),
      "user-bruno",
    )
    await user.click(
      screen.getByRole("button", { name: "Gerar exportação LGPD" }),
    )
    await user.click(
      await screen.findByRole("button", { name: "Baixar pacote JSON" }),
    )

    expect(privacy.submitDataSubjectRequest).toHaveBeenCalledWith(
      "EXPORT",
      "user-bruno",
    )
    expect(createObjectURL).toHaveBeenCalledTimes(1)
    expect(click).toHaveBeenCalledTimes(1)
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:lgpd")
    vi.unstubAllGlobals()
  })

  it("mostra o erro da API quando a solicitação LGPD falha", async () => {
    const user = userEvent.setup()
    const privacy = privacyConfig({
      submitDataSubjectRequest: vi
        .fn()
        .mockRejectedValue(new Error("Titular inexistente")),
    })
    render(<PrivacyPanel privacy={privacy} isAdmin />)

    await user.click(
      screen.getByRole("button", { name: "Gerar exportação LGPD" }),
    )

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Titular inexistente",
    )
  })

  it("sem equipe, pede o ID do titular e exige que ele seja informado", async () => {
    const user = userEvent.setup()
    const privacy = privacyConfig({ teamUsers: [] })
    render(<PrivacyPanel privacy={privacy} isAdmin />)

    await user.click(
      screen.getByRole("button", { name: "Gerar exportação LGPD" }),
    )
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Selecione ou informe o titular dos dados.",
    )

    await user.type(
      screen.getByLabelText("ID do titular dos dados"),
      "  user-carla  ",
    )
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
    await user.click(
      screen.getByRole("button", { name: "Gerar exportação LGPD" }),
    )

    await waitFor(() =>
      expect(privacy.submitDataSubjectRequest).toHaveBeenCalledWith(
        "EXPORT",
        "user-carla",
      ),
    )
  })

  it("seleciona o primeiro membro quando a equipe chega depois", () => {
    const privacy = privacyConfig({ teamUsers: [] })
    const { rerender } = render(<PrivacyPanel privacy={privacy} isAdmin />)

    rerender(
      <PrivacyPanel
        privacy={{ ...privacy, teamUsers: [ana, bruno] }}
        isAdmin
      />,
    )

    expect(screen.getByLabelText("Titular dos dados")).toHaveValue("user-ana")
  })
})
