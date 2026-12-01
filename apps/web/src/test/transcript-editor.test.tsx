import { fireEvent, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import App from "@/App"
import type { TranscriptItem, User } from "@/lib/types"
import { TranscriptEditorPanel } from "@/modules/transcripts/TranscriptEditorPanel"
import {
  buildTranscriptExport,
  exportTranscriptToSrt,
  exportTranscriptToTxt,
} from "@/modules/transcripts/transcript-utils"

const demoAdmin: User = {
  id: "user-demo-admin",
  institutionId: "inst-demo",
  name: "Marina Carvalho",
  email: "marina@demo.com",
  role: "Administrador da instituição",
  status: "Ativo",
}

describe("Editor de transcrição com player sincronizado (FE-09 — RF-11, RF-12, RF-13, RF-14)", () => {
  it("sincroniza clique no trecho com o player, destaca trecho atual, edita texto/falante, propaga renomeação e filtra baixa confiança", async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(
      screen.getByRole("button", { name: /Acessar demonstração/i }),
    )
    await user.click(screen.getByRole("button", { name: "Transcrições" }))

    await user.click(
      screen.getByRole("button", { name: /Abrir editor sincronizado/i }),
    )

    const editorRegion = screen.getByRole("region", {
      name: /Editor de transcrição: Transcrição — Reunião Pedagógica — Maio/i,
    })
    expect(editorRegion).toBeInTheDocument()

    // 1. Clique no trecho leva ao instante no vídeo e destaca o trecho atual (RF-12)
    const videoPlayer = within(editorRegion).getByLabelText(
      /Player sincronizado de Transcrição — Reunião Pedagógica — Maio/i,
    ) as HTMLVideoElement

    await user.click(
      within(editorRegion).getByRole("button", {
        name: /Ir para 00:00:29 — Rafael Nunes/i,
      }),
    )
    expect(videoPlayer.currentTime).toBe(29)
    expect(
      within(editorRegion).getByTestId("editor-current-time"),
    ).toHaveTextContent("Posição atual do player: 29s")

    // Evento timeupdate do player atualiza o destaque automaticamente para o trecho 3 (00:00:47 - 00:01:05)
    videoPlayer.currentTime = 50
    fireEvent.timeUpdate(videoPlayer)
    expect(
      within(editorRegion).getByTestId("editor-current-time"),
    ).toHaveTextContent("Posição atual do player: 50s")

    // 2. Marcação e filtro de trechos de baixa confiança (RF-14)
    expect(
      within(editorRegion).getByText(/Baixa confiança \(72%\)/i),
    ).toBeInTheDocument()
    const lowConfCheckbox = within(editorRegion).getByRole("checkbox", {
      name: /Somente baixa confiança/i,
    })
    await user.click(lowConfCheckbox)
    expect(
      within(editorRegion).getByText(/feira de ciências/i),
    ).toBeInTheDocument()
    expect(
      within(editorRegion).queryByText(/revisando o calendário/i),
    ).not.toBeInTheDocument()
    await user.click(lowConfCheckbox)

    // 3. Edição de texto e troca de falante em um trecho (RF-12)
    await user.click(
      within(editorRegion).getByRole("button", {
        name: /Editar trecho 00:00:47/i,
      }),
    )
    await user.selectOptions(
      within(editorRegion).getByLabelText("Selecionar falante do trecho"),
      "Rafael Nunes",
    )
    const textArea = within(editorRegion).getByLabelText("Texto do trecho")
    await user.clear(textArea)
    await user.type(
      textArea,
      "Orçamento da feira de ciências confirmado com a secretaria.",
    )
    await user.click(
      within(editorRegion).getByRole("button", { name: /Salvar trecho/i }),
    )
    expect(
      within(editorRegion).getByText(
        "Orçamento da feira de ciências confirmado com a secretaria.",
      ),
    ).toBeInTheDocument()

    // 4. Renomear falante com propagação para todos os trechos (RF-11, RN-17)
    await user.click(
      within(editorRegion).getByRole("button", {
        name: /Renomear falante Rafael Nunes/i,
      }),
    )
    const renameInput = within(editorRegion).getByLabelText(
      /Novo nome para Rafael Nunes/i,
    )
    await user.clear(renameInput)
    await user.type(renameInput, "Prof. Rafael Nunes")
    await user.click(
      within(editorRegion).getByRole("button", { name: "Aplicar" }),
    )

    expect(
      within(editorRegion).getAllByText("Prof. Rafael Nunes").length,
    ).toBeGreaterThanOrEqual(2)
    expect(
      within(editorRegion).queryByRole("button", {
        name: /Renomear falante Rafael Nunes/i,
      }),
    ).not.toBeInTheDocument()

    // 5. Exportação (TXT, DOCX e SRT) (RF-13)
    await user.click(
      within(editorRegion).getByRole("button", { name: /Exportar SRT/i }),
    )
    expect(
      screen.getByText(/Transcrição exportada:.*\.srt/i),
    ).toBeInTheDocument()
  })

  it("virtualiza a lista de trechos para transcrições longas (120 trechos) e gera exportações TXT, DOCX e SRT válidas", () => {
    const longTranscript: TranscriptItem = {
      id: "tr-long",
      institutionId: "inst-demo",
      mediaId: "media-1",
      title: "Audiência Pública — Plano Diretor",
      language: "pt-BR",
      speakersCount: 2,
      updatedAt: "2026-12-01T12:00:00.000Z",
      segments: Array.from({ length: 120 }, (_, index) => {
        const startSec = index * 10
        const endSec = startSec + 9
        const fmt = (sec: number) => {
          const h = Math.floor(sec / 3600)
          const m = Math.floor((sec % 3600) / 60)
          const s = sec % 60
          return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
        }
        return {
          id: `long-seg-${index + 1}`,
          speaker: index % 2 === 0 ? "Falante 1" : "Falante 2",
          startTime: fmt(startSec),
          endTime: fmt(endSec),
          text: `Trecho número ${index + 1} da audiência pública.`,
          confidence: index % 10 === 0 ? 0.7 : 0.96,
        }
      }),
    }

    render(
      <TranscriptEditorPanel
        transcript={longTranscript}
        currentUser={demoAdmin}
        onClose={vi.fn()}
        onUpdateSegment={vi.fn()}
        onRenameSpeaker={vi.fn()}
      />,
    )

    const viewport = screen.getByRole("region", {
      name: "Lista de trechos da transcrição",
    })
    expect(viewport).toHaveAttribute("data-virtualized", "true")
    expect(screen.getByTestId("virtualization-indicator")).toHaveTextContent(
      /Lista virtualizada:.*de 120 trechos/i,
    )

    // Verifica que muito menos de 120 elementos <article> foram montados no DOM
    const renderedArticles = within(viewport).getAllByRole("article")
    expect(renderedArticles.length).toBeLessThan(30)
    expect(renderedArticles.length).toBeGreaterThan(0)

    // Verifica saída formatada de TXT, SRT e DOCX
    const txt = exportTranscriptToTxt(longTranscript)
    expect(txt).toContain("[00:00:00 - 00:00:09] Falante 1: Trecho número 1")

    const srt = exportTranscriptToSrt(longTranscript)
    expect(srt).toContain("1\n00:00:00,000 --> 00:00:09,000\nFalante 1:")

    const docxArtifact = buildTranscriptExport(longTranscript, "docx")
    expect(docxArtifact.fileName).toMatch(/\.docx$/)
    expect(docxArtifact.content).toContain("Audiência Pública — Plano Diretor")
  })
})
