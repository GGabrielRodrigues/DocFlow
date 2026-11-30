import { act, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"
import App from "@/App"
import { getAccessToken, getRefreshToken, httpClient } from "@/lib/http-client"
import { docflowApi } from "@/lib/mock-api"

describe("Cadastro de instituição, login, recuperação de senha, sessão e rotas protegidas (FE-04 — RF-01, RF-02, RF-04)", () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it("permite cadastrar nova instituição com validação de CNPJ e criar o primeiro administrador (RF-01, RN-02)", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Cadastrar uma instituição/i }),
    )

    // Tenta enviar com CNPJ inválido (menos de 14 dígitos)
    await user.type(
      screen.getByLabelText(/Nome da instituição/i),
      "Instituto Cidadania Plena",
    )
    await user.type(screen.getByLabelText(/CNPJ/i), "12345")
    await user.type(
      screen.getByLabelText(/E-mail institucional/i),
      "contato@cidadaniaplena.org.br",
    )
    await user.click(screen.getByRole("button", { name: /Continuar/i }))

    expect(
      screen.getByText(/Informe um CNPJ válido com 14 dígitos\./i),
    ).toBeInTheDocument()

    // Corrige para CNPJ de 14 dígitos
    const cnpjInput = screen.getByLabelText(/CNPJ/i)
    await user.clear(cnpjInput)
    await user.type(cnpjInput, "98.765.432/0001-10")
    await user.click(screen.getByRole("button", { name: /Continuar/i }))

    // Etapa 2: Primeiro Administrador
    expect(
      screen.getByRole("heading", { name: /Crie sua conta de administrador/i }),
    ).toBeInTheDocument()

    await user.type(
      screen.getByLabelText(/Nome completo/i),
      "Clarice Lispector",
    )
    await user.type(
      screen.getByLabelText(/E-mail de acesso/i),
      "clarice@cidadaniaplena.org.br",
    )
    await user.type(screen.getByLabelText(/^Senha$/i), "senhaForte123")
    await user.type(screen.getByLabelText(/Confirme a senha/i), "senhaForte123")
    await user.click(
      screen.getByRole("button", { name: /Criar conta e acessar/i }),
    )

    expect(
      screen.getByRole("heading", { name: /Bom dia, Clarice\./i }),
    ).toBeInTheDocument()
    expect(screen.getByText("Instituto Cidadania Plena")).toBeInTheDocument()
    expect(getAccessToken()).toBeTruthy()
    expect(getRefreshToken()).toBeTruthy()
  })

  it("completa o fluxo de esqueci minha senha e redefinição com token de uso único (RF-02)", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Entrar na minha conta/i }),
    )
    await user.click(
      screen.getByRole("button", { name: /Esqueci minha senha/i }),
    )

    expect(
      screen.getByRole("heading", { name: /Esqueceu sua senha\?/i }),
    ).toBeInTheDocument()

    await user.type(
      screen.getByLabelText(/E-mail institucional/i),
      "rafael@horizonte.edu.br",
    )
    await user.click(
      screen.getByRole("button", {
        name: /Enviar instruções de recuperação/i,
      }),
    )

    const tokenElement = screen.getByTestId("recovery-demo-token")
    const issuedToken = tokenElement.textContent || ""
    expect(issuedToken).toMatch(/^RST-/)

    await user.click(
      screen.getByRole("button", { name: /Redefinir senha agora/i }),
    )

    expect(
      screen.getByRole("heading", { name: /Crie uma nova senha/i }),
    ).toBeInTheDocument()
    expect(screen.getByLabelText(/Código de recuperação/i)).toHaveValue(
      issuedToken,
    )

    await user.type(screen.getByLabelText(/^Nova senha$/i), "novaSenha456")
    await user.type(
      screen.getByLabelText(/Confirmar nova senha/i),
      "novaSenha456",
    )
    await user.click(screen.getByRole("button", { name: /Salvar nova senha/i }))

    // O token não pode ser reutilizado (uso único)
    expect(docflowApi.resetPassword(issuedToken, "outraSenha789")).toBe(false)

    // Faz login com a nova senha
    await user.type(screen.getByLabelText(/E-mail/i), "rafael@horizonte.edu.br")
    await user.type(screen.getByLabelText(/Senha/i), "novaSenha456")
    await user.click(screen.getByRole("button", { name: /^Entrar$/i }))

    expect(
      screen.getByRole("heading", { name: /Bom dia, Rafael\./i }),
    ).toBeInTheDocument()
  })

  it("renova a sessão automaticamente em respostas 401 e redireciona para o login quando a sessão expira (RF-02)", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    expect(
      screen.getByRole("heading", { name: /Bom dia, Marina\./i }),
    ).toBeInTheDocument()

    const initialAccessToken = getAccessToken()
    const initialRefreshToken = getRefreshToken()

    // Simula resposta 401 seguida de 200 após rotação automática do token
    vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            type: "https://api.docflow.com.br/errors/token-expired",
            title: "Token expirado",
            status: 401,
          }),
          {
            status: 401,
            headers: { "Content-Type": "application/problem+json" },
          },
        ),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ status: "ok" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )

    const response = await httpClient.get<{ status: string }>("/api/v1/auth/me")
    expect(response.status).toBe("ok")
    expect(getAccessToken()).not.toBe(initialAccessToken)
    expect(getRefreshToken()).not.toBe(initialRefreshToken)

    // Ao expirar a sessão definitivamente, redireciona para a tela de login com aviso
    act(() => {
      docflowApi.expireSession()
    })

    expect(
      screen.getByRole("heading", { name: /Entre para continuar/i }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Sua sessão expirou\. Faça login novamente/i),
    ).toBeInTheDocument()
  })

  it("bloqueia login de usuário inativo (RN-04) e redireciona rotas protegidas por perfil (/users e /audit) para Funcionário (RF-04, RN-03)", async () => {
    const user = userEvent.setup()
    render(<App />)

    // Faz login como Funcionário (Rafael Nunes)
    await user.click(
      screen.getByRole("button", { name: /Entrar na minha conta/i }),
    )
    await user.type(screen.getByLabelText(/E-mail/i), "rafael@horizonte.edu.br")
    await user.type(screen.getByLabelText(/Senha/i), "demo123")
    await user.click(screen.getByRole("button", { name: /^Entrar$/i }))

    expect(
      screen.getByRole("heading", { name: /Bom dia, Rafael\./i }),
    ).toBeInTheDocument()

    // Tenta navegar diretamente para /users sendo Funcionário — ProtectedRoute redireciona para /
    act(() => {
      window.history.pushState({}, "", "/users")
      window.dispatchEvent(new PopStateEvent("popstate"))
    })
    expect(
      screen.getByRole("heading", { name: /Bom dia, Rafael\./i }),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole("heading", { name: /Equipe da instituição/i }),
    ).not.toBeInTheDocument()

    // Inativa Rafael como Administrador e verifica bloqueio de login (RN-04)
    const admin = docflowApi
      .getStore()
      .users.find((u) => u.id === "user-demo-admin")!
    docflowApi.saveEmployee(admin, {
      id: "user-demo-employee",
      institutionId: "inst-demo",
      name: "Rafael Nunes",
      email: "rafael@horizonte.edu.br",
      role: "Funcionário",
      status: "Inativo",
    })

    await user.click(
      screen.getByRole("button", {
        name: /Encerrar sessão de Rafael Nunes/i,
      }),
    )
    await user.click(
      screen.getByRole("button", { name: /Entrar na minha conta/i }),
    )
    await user.type(screen.getByLabelText(/E-mail/i), "rafael@horizonte.edu.br")
    await user.type(screen.getByLabelText(/Senha/i), "demo123")
    await user.click(screen.getByRole("button", { name: /^Entrar$/i }))

    expect(screen.getByRole("alert")).toHaveTextContent(
      /Sua conta está inativa\. Contate o administrador da instituição/i,
    )
  })
})
