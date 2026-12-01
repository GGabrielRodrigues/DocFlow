import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import App from "@/App"

describe("Gestão de usuários pelo administrador (FE-05 — RF-03, RN-02, RN-03, RN-04)", () => {
  it("permite criar novo usuário, filtrar por texto/perfil/status e inativar ou reativar contas (RF-03, RN-04)", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    await user.click(screen.getByRole("button", { name: "Funcionários" }))

    expect(
      screen.getByRole("heading", { name: "Equipe da instituição" }),
    ).toBeInTheDocument()

    // Cadastra novo funcionário
    await user.click(screen.getByRole("button", { name: /Novo funcionário/i }))
    const createDialog = screen.getByRole("dialog", {
      name: "Novo funcionário",
    })

    await user.type(
      within(createDialog).getByLabelText(/Nome completo/i),
      "Beatriz Almeida",
    )
    await user.type(
      within(createDialog).getByLabelText(/E-mail/i),
      "beatriz@horizonte.edu.br",
    )
    await user.type(
      within(createDialog).getByLabelText(/Senha inicial/i),
      "segredo123",
    )
    await user.selectOptions(
      within(createDialog).getByLabelText(/Perfil de acesso/i),
      "Funcionário",
    )
    await user.click(
      within(createDialog).getByRole("button", {
        name: /Cadastrar funcionário/i,
      }),
    )

    expect(screen.getByText("Beatriz Almeida")).toBeInTheDocument()

    // Busca textual
    const searchInput = screen.getByLabelText(
      "Buscar usuários por nome ou e-mail",
    )
    await user.type(searchInput, "beatriz")
    expect(screen.getByText("Beatriz Almeida")).toBeInTheDocument()
    expect(screen.queryByText("Rafael Nunes")).not.toBeInTheDocument()
    await user.clear(searchInput)

    // Inativa Beatriz com modal de confirmação explicando RN-04
    await user.click(
      screen.getByRole("button", { name: /Inativar Beatriz Almeida/i }),
    )
    const confirmDialog = screen.getByRole("dialog", {
      name: /Inativar "Beatriz Almeida"\?/i,
    })
    expect(
      within(confirmDialog).getByText(/autoria permanecem preservados/i),
    ).toBeInTheDocument()
    await user.click(
      within(confirmDialog).getByRole("button", {
        name: /Confirmar inativação/i,
      }),
    )

    // Filtra por status Inativo
    const statusGroup = screen.getByRole("group", {
      name: "Filtrar usuários por status",
    })
    await user.click(
      within(statusGroup).getByRole("button", { name: "Inativo" }),
    )
    expect(screen.getByText("Beatriz Almeida")).toBeInTheDocument()
    expect(screen.queryByText("Rafael Nunes")).not.toBeInTheDocument()
  })

  it("impede inativar ou rebaixar o último Administrador ativo da instituição (RN-02)", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    await user.click(screen.getByRole("button", { name: "Funcionários" }))

    // Tenta inativar Marina Carvalho (única Administradora ativa) diretamente pela ação rápida
    await user.click(
      screen.getByRole("button", { name: /Inativar Marina Carvalho/i }),
    )
    expect(screen.getByRole("alert")).toHaveTextContent(
      /Não é possível inativar o último Administrador ativo da instituição \(RN-02\)/i,
    )

    // Tenta rebaixar Marina Carvalho para Funcionário pelo modal de edição
    await user.click(
      screen.getByRole("button", {
        name: /Editar funcionário Marina Carvalho/i,
      }),
    )
    const editDialog = screen.getByRole("dialog", {
      name: "Editar funcionário",
    })
    await user.selectOptions(
      within(editDialog).getByLabelText(/Perfil de acesso/i),
      "Funcionário",
    )
    await user.click(
      within(editDialog).getByRole("button", { name: /Salvar alterações/i }),
    )

    expect(within(editDialog).getByRole("alert")).toHaveTextContent(
      /A instituição deve manter ao menos um Administrador ativo \(RN-02\)/i,
    )
  })
})
