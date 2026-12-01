import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import App from "@/App"

describe("Biblioteca de modelos (FE-11 — RF-15, RF-16, RN-03, RN-12)", () => {
  it("permite ao administrador criar modelo com campos, publicar nova versão, pré-visualizar versões e ativar/desativar", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    await user.click(screen.getByRole("button", { name: "Modelos" }))

    expect(
      screen.getByRole("heading", { name: "Modelos de documentos" }),
    ).toBeInTheDocument()
    expect(screen.getByText("Ata de reunião")).toBeInTheDocument()
    expect(screen.getByText("Ofício institucional")).toBeInTheDocument()
    expect(screen.getByText("Prestação mensal")).toBeInTheDocument()

    // 1. Cria novo modelo institucional com 2 campos
    await user.click(screen.getByRole("button", { name: /Novo modelo/i }))
    const createDialog = screen.getByRole("dialog", {
      name: "Criar modelo institucional",
    })

    await user.type(
      within(createDialog).getByLabelText(/Nome do modelo/i),
      "Ata do Conselho Escolar",
    )
    await user.type(
      within(createDialog).getByLabelText(/Descrição do modelo/i),
      "Modelo oficial para decisões do conselho escolar.",
    )
    await user.click(
      within(createDialog).getByRole("button", { name: /Adicionar campo/i }),
    )
    await user.type(
      within(createDialog).getByLabelText("Campo 2"),
      "Pauta deliberada",
    )
    await user.click(
      within(createDialog).getByRole("button", {
        name: /Criar modelo \(v1\)/i,
      }),
    )

    expect(screen.getByText("Ata do Conselho Escolar")).toBeInTheDocument()

    // 2. Publica nova versão (v2) do modelo institucional "Prestação mensal"
    await user.click(
      screen.getByRole("button", { name: /Editar modelo Prestação mensal/i }),
    )
    const editDialog = screen.getByRole("dialog", {
      name: /Editar "Prestação mensal" \(publicar v2\)/i,
    })
    await user.type(
      within(editDialog).getByLabelText(/Nota da nova versão/i),
      "Inclusão de campo de responsável financeiro",
    )
    await user.click(
      within(editDialog).getByRole("button", { name: /Adicionar campo/i }),
    )
    await user.type(
      within(editDialog).getByLabelText("Campo 4"),
      "Responsável financeiro",
    )
    await user.click(
      within(editDialog).getByRole("button", { name: /Publicar versão v2/i }),
    )

    expect(
      screen.getByText(/Nova versão v2 de "Prestação mensal" publicada/i),
    ).toBeInTheDocument()

    // 3. Pré-visualiza o modelo e alterna entre v2 e v1 (histórico imutável RN-12)
    const card = screen
      .getByText("Prestação mensal")
      .closest("article") as HTMLElement
    await user.click(
      within(card).getByRole("button", { name: "Pré-visualizar" }),
    )

    const previewDialog = screen.getByRole("dialog", {
      name: "Prestação mensal",
    })
    expect(
      within(previewDialog).getByText("Responsável financeiro"),
    ).toBeInTheDocument()

    // Volta para v1 no seletor — o campo adicionado na v2 não deve existir na v1
    await user.selectOptions(
      within(previewDialog).getByLabelText("Selecionar versão do modelo"),
      "1",
    )
    expect(
      within(previewDialog).queryByText("Responsável financeiro"),
    ).not.toBeInTheDocument()
    expect(
      within(previewDialog).getByText("Mês de referência"),
    ).toBeInTheDocument()

    await user.click(
      within(previewDialog).getByRole("button", { name: "Fechar" }),
    )

    // 4. Desativa e filtra por Inativos
    await user.click(
      screen.getByRole("button", {
        name: /Desativar modelo Prestação mensal/i,
      }),
    )
    expect(
      screen.getByText(/Modelo "Prestação mensal" desativado/i),
    ).toBeInTheDocument()

    const filterGroup = screen.getByRole("group", {
      name: "Filtrar modelos por status ou origem",
    })
    await user.click(
      within(filterGroup).getByRole("button", { name: "Inativos" }),
    )
    expect(screen.getByText("Prestação mensal")).toBeInTheDocument()
    expect(screen.queryByText("Ata de reunião")).not.toBeInTheDocument()
  })

  it("permite ao Funcionário consultar e pré-visualizar modelos, mas restringe criação/edição ao Administrador (RN-03)", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Entrar na minha conta/i }),
    )
    await user.type(screen.getByLabelText(/E-mail/i), "rafael@horizonte.edu.br")
    await user.type(screen.getByLabelText(/Senha/i), "demo123")
    await user.click(screen.getByRole("button", { name: /^Entrar$/i }))

    await user.click(screen.getByRole("button", { name: "Modelos" }))

    expect(screen.getByText("Ata de reunião")).toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: /Novo modelo/i }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole("button", { name: /Editar modelo/i }),
    ).not.toBeInTheDocument()
  })
})
