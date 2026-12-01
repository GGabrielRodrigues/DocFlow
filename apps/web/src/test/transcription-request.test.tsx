import { act, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import App from "@/App"
import { docflowApi, getStoreSnapshot } from "@/lib/mock-api"

describe("Solicitar e acompanhar transcrição (FE-08 — RF-09, RF-10, RN-05, RN-15, RN-17)", () => {
  it("permite solicitar transcrição pelo modal em Transcrições com validação de consentimento (RN-15) e acompanha o progresso em tempo real", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    await user.click(screen.getByRole("button", { name: "Transcrições" }))

    expect(
      screen.getByRole("heading", {
        name: "Fila e acompanhamento de transcrições",
      }),
    ).toBeInTheDocument()

    // Abre o modal de solicitação de transcrição
    await user.click(
      screen.getByRole("button", { name: /Solicitar transcrição/i }),
    )

    const dialog = screen.getByRole("dialog", {
      name: "Nova transcrição com diarização",
    })
    expect(dialog).toBeInTheDocument()
    expect(
      within(dialog).getByText(/Idioma: Português \(pt-BR\)/i),
    ).toBeInTheDocument()

    // Seleciona a gravação pronta "Conselho Escolar — Planejamento Semestral" (media-2)
    await user.selectOptions(
      within(dialog).getByLabelText(/Gravação de mídia/i),
      "media-2",
    )

    // Desmarca consentimento (RN-15) e tenta enviar — deve bloquear com mensagem clara
    const consentCheckbox = within(dialog).getByRole("checkbox")
    await user.click(consentCheckbox)
    await user.click(
      within(dialog).getByRole("button", { name: /Iniciar transcrição/i }),
    )
    expect(within(dialog).getByRole("alert")).toHaveTextContent(
      /Confirme o consentimento institucional/i,
    )

    // Reativa consentimento e envia
    await user.click(consentCheckbox)
    await user.click(
      within(dialog).getByRole("button", { name: /Iniciar transcrição/i }),
    )

    expect(
      screen.getByText(/Transcrição solicitada e adicionada à fila \(pt-BR\)/i),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/Acompanhando transcrições em tempo real/i),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("progressbar", {
        name: /Progresso da transcrição de Conselho Escolar — Planejamento Semestral/i,
      }),
    ).toHaveAttribute("aria-valuenow", "15")

    // Avança o job de transcrição até concluir e gerar transcrição com Falante 1 / Falante 2 (RN-17)
    act(() => {
      docflowApi.advanceTranscriptionJobs("inst-demo")
      docflowApi.advanceTranscriptionJobs("inst-demo")
      docflowApi.advanceTranscriptionJobs("inst-demo")
    })

    const snapshot = getStoreSnapshot()
    const createdTranscript = snapshot.transcripts.find(
      (tr) => tr.mediaId === "media-2",
    )
    expect(createdTranscript).toBeDefined()
    expect(createdTranscript?.language).toBe("pt-BR")
    expect(createdTranscript?.segments[0]?.speaker).toBe("Falante 1")
    expect(createdTranscript?.segments[1]?.speaker).toBe("Falante 2")
    expect(snapshot.media.find((m) => m.id === "media-2")?.status).toBe(
      "Transcrito",
    )
  })

  it("permite solicitar transcrição diretamente da Biblioteca de Mídias, cancelar e reprocessar o job (RF-09)", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    await user.click(screen.getByRole("button", { name: "Mídias" }))

    // Clica na ação rápida de transcrição da mídia pronta (media-2)
    await user.click(
      screen.getByRole("button", {
        name: /Solicitar transcrição de Conselho Escolar — Planejamento Semestral/i,
      }),
    )

    // Redireciona para Transcrições com o job na fila
    expect(
      screen.getByRole("heading", { name: "Transcrições com diarização" }),
    ).toBeInTheDocument()

    // Cancela o job de transcrição
    await user.click(
      screen.getByRole("button", {
        name: /Cancelar transcrição de Conselho Escolar — Planejamento Semestral/i,
      }),
    )
    expect(screen.getByText("Transcrição cancelada.")).toBeInTheDocument()

    // Reprocessa o job cancelado
    await user.click(
      screen.getByRole("button", {
        name: /Reprocessar transcrição de Conselho Escolar — Planejamento Semestral/i,
      }),
    )
    expect(
      screen.getByText("Reprocessamento da transcrição iniciado."),
    ).toBeInTheDocument()
  })
})
