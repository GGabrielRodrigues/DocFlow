import { act, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"
import App from "@/App"
import { docflowApi, getStoreSnapshot } from "@/lib/mock-api"

describe("Compressão de vídeo ilimitada (FE-10 — RF-08, RN-18)", () => {
  it("permite selecionar perfil, acompanha progresso, preserva o original como novo arquivo, exibe comparativo antes/depois e faz download", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    await user.click(screen.getByRole("button", { name: "Mídias" }))

    // Abre o modal de compressão pelo botão da linha de vídeo "Reunião Pedagógica — Maio"
    await user.click(
      screen.getByRole("button", {
        name: /Comprimir vídeo Reunião Pedagógica — Maio/i,
      }),
    )

    const dialog = screen.getByRole("dialog", {
      name: "Comprimir gravação de vídeo",
    })
    expect(dialog).toBeInTheDocument()
    expect(
      within(dialog).getByText(
        /Compressão ilimitada e não destrutiva \(RN-18\)/i,
      ),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText(/Estimativa antes → depois/i),
    ).toBeInTheDocument()

    // Seleciona o perfil "Somente áudio"
    await user.click(within(dialog).getByLabelText(/Somente áudio/i))
    await user.click(
      within(dialog).getByRole("button", { name: /Iniciar compressão/i }),
    )

    expect(
      screen.getByText(/Compressão adicionada à fila/i),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("heading", { name: "Compressões de vídeo" }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole("progressbar", {
        name: /Progresso da compressão de Reunião Pedagógica — Maio/i,
      }),
    ).toHaveAttribute("aria-valuenow", "15")

    // Avança o job de compressão até concluir
    act(() => {
      docflowApi.advanceCompressionJobs("inst-demo")
      docflowApi.advanceCompressionJobs("inst-demo")
      docflowApi.advanceCompressionJobs("inst-demo")
    })

    // Verifica na store que o original foi preservado e um novo arquivo foi criado (RN-18)
    const snapshot = getStoreSnapshot()
    expect(snapshot.media.some((m) => m.id === "media-1")).toBe(true)
    const compressedMedia = snapshot.media.find((m) =>
      m.fileName.includes("somente-audio.m4a"),
    )
    expect(compressedMedia).toBeDefined()
    expect(compressedMedia?.sizeBytes).toBeLessThan(420 * 1024 * 1024)

    // Reabre Mídias para refletir o estado atualizado do store (ou navega e volta)
    await user.click(screen.getByRole("button", { name: "Documentos" }))
    await user.click(screen.getByRole("button", { name: "Mídias" }))

    // Comparativo antes/depois (-88%) e botão de download do arquivo comprimido
    expect(screen.getByText(/-88%/i)).toBeInTheDocument()
    await user.click(
      screen.getByRole("button", {
        name: /Baixar versão comprimida de Reunião Pedagógica — Maio/i,
      }),
    )
    expect(
      screen.getByText(
        /Download iniciado: "reuniao-pedagogica-maio-somente-audio\.m4a"/i,
      ),
    ).toBeInTheDocument()
  })

  it("permite cancelar e reprocessar um job de compressão em andamento (RF-08, RF-09)", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    await user.click(screen.getByRole("button", { name: "Mídias" }))

    await user.click(screen.getByRole("button", { name: "Comprimir vídeo" }))
    const dialog = screen.getByRole("dialog", {
      name: "Comprimir gravação de vídeo",
    })
    await user.click(
      within(dialog).getByRole("button", { name: /Iniciar compressão/i }),
    )

    await user.click(
      screen.getByRole("button", {
        name: /Cancelar compressão de Reunião Pedagógica — Maio/i,
      }),
    )
    expect(screen.getByText("Compressão cancelada.")).toBeInTheDocument()

    await user.click(
      screen.getByRole("button", {
        name: /Reprocessar compressão de Reunião Pedagógica — Maio/i,
      }),
    )
    expect(
      screen.getByText("Reprocessamento da compressão iniciado."),
    ).toBeInTheDocument()
  })
})
