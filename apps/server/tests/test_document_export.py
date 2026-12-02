from __future__ import annotations

from io import BytesIO
from pathlib import Path
from subprocess import CompletedProcess

import pytest
from docx import Document

from docflow.tasks.document_export import (
    DocumentExportRenderError,
    render_document_export,
)


def test_docx_template_replaces_supported_fields() -> None:
    template = Document()
    template.add_paragraph("Título: {{ title }}")
    template.add_paragraph("Participantes: {{ participantes }}")
    template_content = BytesIO()
    template.save(template_content)

    rendered = render_document_export(
        title="Ata de reunião",
        sections={"pauta": "Aprovação do orçamento"},
        extracted_fields={"participantes": {"value": ["Joana", "Caio"]}},
        template_format="DOCX",
        template_content=template_content.getvalue(),
        export_format="DOCX",
    )

    document = Document(BytesIO(rendered))
    assert document.paragraphs[0].text == "Título: Ata de reunião"
    assert document.paragraphs[1].text == "Participantes: Joana\nCaio"


def test_html_to_pdf_uses_escaped_context_and_libreoffice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    converted_sources: list[str] = []

    def fake_run(args: list[str], **kwargs: object) -> CompletedProcess[str]:
        source = Path(args[-1])
        converted_sources.append(source.read_text(encoding="utf-8"))
        output_format = args[args.index("--convert-to") + 1].split(":")[0]
        source.with_suffix(f".{output_format}").write_bytes(
            b"%PDF-1.7" if output_format == "pdf" else b"fake docx"
        )
        return CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("docflow.tasks.document_export.subprocess.run", fake_run)

    rendered = render_document_export(
        title="<script>alert(1)</script>",
        sections={"pauta": "A pauta"},
        extracted_fields={"participantes": {"value": ["Joana"]}},
        template_format="HTML",
        template_content=b"<h1>{{ title }}</h1><p>{{ participantes }}</p>",
        export_format="PDF",
    )

    assert rendered.startswith(b"%PDF-")
    assert len(converted_sources) == 2
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in converted_sources[0]
    assert "<p>Joana</p>" in converted_sources[0]


def test_missing_docx_field_fails_instead_of_exporting_an_incomplete_document() -> None:
    template = Document()
    template.add_paragraph("Responsável: {{ responsavel }}")
    template_content = BytesIO()
    template.save(template_content)

    with pytest.raises(DocumentExportRenderError, match="campo inexistente"):
        render_document_export(
            title="Ata",
            sections={},
            extracted_fields={},
            template_format="DOCX",
            template_content=template_content.getvalue(),
            export_format="DOCX",
        )
