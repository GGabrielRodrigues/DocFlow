import { render, screen, waitFor } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"
import type {
  ExtractedField,
  Template,
  TranscriptItem,
  User,
} from "@/lib/types"
import { DocumentEditorPanel } from "@/modules/documents/DocumentEditorPanel"
import {
  DocumentFormPage,
  type DocumentWizardApiHandlers,
  type LoadedApiGeneratedDocument,
} from "@/modules/documents/DocumentFormPage"

const user: User = {
  id: "11111111-1111-4111-8111-111111111111",
  institutionId: "22222222-2222-4222-8222-222222222222",
  name: "Marina Silva",
  email: "marina@instituicao.org",
  role: "Administrador da instituição",
  status: "Ativo",
}

const template: Template = {
  id: "33333333-3333-4333-8333-333333333333",
  institutionId: user.institutionId,
  name: "Ata de reunião",
  type: "Ata",
  description: "Ata padrão",
  status: "Ativo",
  currentVersion: 1,
  versions: [
    {
      versionNumber: 1,
      createdAt: "2026-04-01T10:00:00Z",
      changeNote: "Versão inicial",
      fields: [
        {
          id: "f-1",
          key: "pauta",
          label: "Pauta",
          format: "Texto",
          required: true,
        },
      ],
    },
  ],
}

const transcripts: TranscriptItem[] = [
  {
    id: "44444444-4444-4444-8444-444444444444",
    institutionId: user.institutionId,
    mediaId: "55555555-5555-4555-8555-555555555555",
    title: "Reunião",
    language: "pt-BR",
    speakersCount: 1,
    updatedAt: "2026-05-10T14:00:00Z",
    segments: [
      {
        id: "seg-1",
        speaker: "Marina Silva",
        startTime: "00:00:12",
        endTime: "00:00:45",
        text: "Abertura da reunião.",
        confidence: 0.96,
      },
    ],
  },
]

const pendingPauta: ExtractedField = {
  key: "pauta",
  label: "Pauta",
  format: "Texto",
  required: true,
  value: "",
  status: "Pendente",
  confidence: null,
  evidences: [],
  missingNote: "A transcrição não menciona a pauta.",
}

const optionalPending: ExtractedField = {
  key: "prazos",
  label: "Prazos",
  format: "Lista",
  required: false,
  value: "",
  status: "Pendente",
  confidence: null,
  evidences: [],
}

const PLACEHOLDER = "[PENDING: A transcrição não menciona a pauta.]"

function renderEditor(onSave = vi.fn().mockResolvedValue(undefined)) {
  render(
    <DocumentEditorPanel
      document={{
        id: "doc-draft",
        title: "Ata em rascunho",
        status: "Rascunho",
        versionNumber: 1,
        sections: {
          pauta: PLACEHOLDER,
          prazos: "[PENDING: Sem prazos]",
          titulo_livre: "Texto livre",
        },
        updatedAt: "2026-05-10T15:00:00Z",
        fields: [pendingPauta, optionalPending],
        pendingRequiredFields: ["Pauta"],
      }}
      versions={[]}
      onBack={vi.fn()}
      onSave={onSave}
      onRegenerateSection={vi.fn()}
      onRunReview={vi.fn()}
      onApplySuggestion={vi.fn()}
      onCompareVersions={vi.fn()}
      onRestoreVersion={vi.fn()}
    />,
  )
  return onSave
}

describe("Editor do rascunho com os campos do modelo", () => {
  it("mostra os campos como no assistente, sem o marcador PENDING", () => {
    renderEditor()

    const pauta = screen.getByRole("textbox", {
      name: "Conteúdo da seção Pauta",
    })
    expect(pauta).toHaveValue("")
    expect(pauta).toHaveAttribute(
      "placeholder",
      expect.stringMatching(/informe o valor manualmente/i),
    )
    expect(screen.queryByDisplayValue(/PENDING/)).not.toBeInTheDocument()
    expect(
      screen.getByText("A transcrição não menciona a pauta."),
    ).toBeInTheDocument()

    const pautaCard = pauta.closest("article")
    expect(pautaCard).toHaveClass("extracted-field-card--danger")
    const optionalCard = screen
      .getByRole("textbox", { name: "Conteúdo da seção Prazos" })
      .closest("article")
    expect(optionalCard).toHaveClass("extracted-field-card--attention")

    const [requiredPill, optionalPill] = screen
      .getAllByText("Pendente")
      .filter((element) => element.classList.contains("status-pill"))
    expect(requiredPill).toHaveClass("status-pill--danger")
    expect(optionalPill).toHaveClass("status-pill--warn")
  })

  it("salva o valor digitado e mantém o marcador do campo deixado em branco", async () => {
    const actor = userEvent.setup()
    const onSave = renderEditor()

    await actor.type(
      screen.getByRole("textbox", { name: "Conteúdo da seção Pauta" }),
      "Orçamento anual",
    )
    await actor.click(
      screen.getByRole("button", { name: /salvar alterações/i }),
    )

    await waitFor(() => expect(onSave).toHaveBeenCalledTimes(1))
    expect(onSave.mock.calls[0]?.[0].sections).toEqual({
      pauta: "Orçamento anual",
      prazos: "[PENDING: Sem prazos]",
      titulo_livre: "Texto livre",
    })
  })
})

describe("Assistente: salvar rascunho", () => {
  function renderWizard() {
    const docId = "99999999-9999-4999-8999-999999999999"
    const generated: LoadedApiGeneratedDocument = {
      documentId: docId,
      versionNumber: 1,
      title: "Ata gerada",
      fields: [pendingPauta],
    }
    const completeField = vi.fn().mockResolvedValue({
      ...generated,
      versionNumber: 2,
      fields: [
        {
          ...pendingPauta,
          value: "Orçamento anual",
          status: "Preenchido",
          confidence: 1,
        },
      ],
    })
    const onCompletedNavigation = vi.fn()
    const handlers: DocumentWizardApiHandlers = {
      startGeneration: vi.fn().mockResolvedValue({
        id: "job-1",
        state: "COMPLETED",
        resource_id: docId,
      }),
      pollJob: vi.fn(),
      cancelJob: vi.fn(),
      loadGeneratedDocument: vi.fn().mockResolvedValue(generated),
      completeField,
      updateTitle: vi.fn(),
      submitForValidation: vi.fn(),
      onCompletedNavigation,
    }
    render(
      <DocumentFormPage
        templates={[template]}
        transcripts={transcripts}
        user={user}
        save={vi.fn()}
        apiHandlers={handlers}
      />,
    )
    return { docId, completeField, onCompletedNavigation }
  }

  async function reachReviewStep() {
    const actor = userEvent.setup()
    await actor.click(
      screen.getByRole("button", { name: /continuar para transcrições/i }),
    )
    await actor.click(
      screen.getByRole("button", {
        name: /continuar para informações extras/i,
      }),
    )
    await actor.click(
      screen.getByRole("button", { name: /gerar documento com ia/i }),
    )
    await screen.findByRole("textbox", { name: "Valor do campo Pauta" })
    return actor
  }

  it("grava os valores digitados em campos pendentes antes de salvar", async () => {
    const { docId, completeField, onCompletedNavigation } = renderWizard()
    const actor = await reachReviewStep()

    const draftButton = screen.getByRole("button", { name: /salvar rascunho/i })
    expect(draftButton).toHaveClass("button--accent")
    expect(
      screen
        .getAllByText("Pendente")
        .find((element) => element.classList.contains("status-pill")),
    ).toHaveClass("status-pill--danger")

    await actor.type(
      screen.getByRole("textbox", { name: "Valor do campo Pauta" }),
      "Orçamento anual",
    )
    await actor.click(draftButton)

    await waitFor(() =>
      expect(onCompletedNavigation).toHaveBeenCalledWith("Rascunho"),
    )
    expect(completeField).toHaveBeenCalledWith(
      docId,
      "pauta",
      1,
      "Orçamento anual",
      template,
    )
  })
})
