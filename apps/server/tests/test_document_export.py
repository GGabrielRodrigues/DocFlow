from __future__ import annotations

import subprocess
from io import BytesIO
from pathlib import Path
from subprocess import CompletedProcess
from uuid import uuid4

import pytest
from docx import Document

from docflow.core.celery import (
    DOCUMENT_EXPORT_TASK,
    create_celery_app,
    job_task_name,
)
from docflow.core.config import Settings
from docflow.domain.jobs import JobType
from docflow.tasks import jobs as jobs_task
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


def test_docx_template_replaces_tables_headers_footers_and_split_runs() -> None:
    template = Document()
    p = template.add_paragraph()
    p.add_run("{{ ")
    p.add_run("title")
    p.add_run(" }}")

    table = template.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Pauta"
    table.cell(0, 1).text = "{{ pauta }}"

    section = template.sections[0]
    section.header.paragraphs[0].text = "Cabeçalho: {{ title }}"
    section.footer.paragraphs[0].text = "Responsável: {{ responsavel }}"

    template_content = BytesIO()
    template.save(template_content)

    rendered = render_document_export(
        title="Ata do Conselho",
        sections={"pauta": "Calendário escolar"},
        extracted_fields={"responsavel": {"value": "Diretora Ana"}},
        template_format="DOCX",
        template_content=template_content.getvalue(),
        export_format="DOCX",
    )

    document = Document(BytesIO(rendered))
    assert document.paragraphs[0].text == "Ata do Conselho"
    assert document.tables[0].cell(0, 1).text == "Calendário escolar"
    assert document.sections[0].header.paragraphs[0].text == "Cabeçalho: Ata do Conselho"
    assert document.sections[0].footer.paragraphs[0].text == "Responsável: Diretora Ana"


def test_html_to_pdf_uses_escaped_context_and_libreoffice(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    converted_sources: list[str] = []
    conversion_filters: list[str] = []

    def fake_run(args: list[str], **kwargs: object) -> CompletedProcess[str]:
        source = Path(args[-1])
        converted_sources.append(source.read_text(encoding="utf-8"))
        conversion_filter = args[args.index("--convert-to") + 1]
        conversion_filters.append(conversion_filter)
        environment = kwargs["env"]
        assert isinstance(environment, dict)
        assert environment["HOME"] == str(source.parent)
        assert Path(environment["XDG_CACHE_HOME"]).is_dir()
        assert Path(environment["XDG_CONFIG_HOME"]).is_dir()
        output_format = conversion_filter.split(":")[0]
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
    assert conversion_filters == [
        "docx:Office Open XML Text",
        "pdf:writer_pdf_Export",
    ]


_ATA_BODY = (
    "<h1>Ata de reunião</h1><p>Data: {{ data_reuniao }}</p>"
    "<h2>Participantes</h2><p>{{ participantes | join(', ') }}</p>"
    "<h2>Pauta</h2><p>{{ pauta }}</p><h2>Deliberações</h2>"
    "<ul>{% for item in deliberacoes %}<li>{{ item }}</li>{% endfor %}</ul>"
    "{% if responsaveis %}<h2>Responsáveis</h2><ul>"
    "{% for item in responsaveis %}<li>{{ item }}</li>{% endfor %}</ul>{% endif %}"
    "{% if encaminhamentos %}<h2>Encaminhamentos</h2><ul>"
    "{% for item in encaminhamentos %}<li>{{ item }}</li>{% endfor %}</ul>{% endif %}"
)
_ATA_SCHEMA = [
    {"key": "data_reuniao", "label": "Data da reunião", "type": "date", "required": True},
    {"key": "participantes", "label": "Participantes", "type": "list", "required": True},
    {"key": "pauta", "label": "Pauta", "type": "text", "required": True},
    {"key": "deliberacoes", "label": "Deliberações", "type": "list", "required": True},
    {"key": "responsaveis", "label": "Responsáveis", "type": "list", "required": False},
    {"key": "encaminhamentos", "label": "Encaminhamentos", "type": "list", "required": False},
]


def _capture_first_html(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    captured_html: list[str] = []

    def fake_run(args: list[str], **kwargs: object) -> CompletedProcess[str]:
        source = Path(args[-1])
        if source.suffix == ".html":
            captured_html.append(source.read_text(encoding="utf-8"))
        conversion_filter = args[args.index("--convert-to") + 1]
        output_format = conversion_filter.split(":")[0]
        source.with_suffix(f".{output_format}").write_bytes(b"%PDF-1.7")
        return CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("docflow.tasks.document_export.subprocess.run", fake_run)
    return captured_html


def test_html_template_iterates_list_items_and_hides_pending_markers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Regressão: listas chegavam ao Jinja como string, e `join`/`for` iteravam
    # caractere por caractere; campos pendentes exibiam o marcador "[PENDING: ...]".
    captured_html = _capture_first_html(monkeypatch)

    render_document_export(
        title="Ata",
        sections={
            "data_reuniao": "2026-12-12",
            "participantes": "Leandro\nGabriel",
            "pauta": "Entrevista sobre avaliação",
            "deliberacoes": "[PENDING: Não ocorreram deliberações]",
            "responsaveis": "[PENDING: Não foram definidos responsáveis]",
            "encaminhamentos": "Leandro enviará o nome do sistema",
        },
        extracted_fields={
            "data_reuniao": {"value": "2026-12-12", "status": "FILLED"},
            "participantes": {"value": ["Leandro", "Gabriel"], "status": "FILLED"},
            "pauta": {"value": "Entrevista sobre avaliação", "status": "FILLED"},
            "deliberacoes": {"value": None, "status": "PENDING"},
            "responsaveis": {"value": None, "status": "PENDING"},
            "encaminhamentos": {
                "value": ["Leandro enviará o nome do sistema"],
                "status": "FILLED",
            },
        },
        fields_schema=_ATA_SCHEMA,
        template_format="HTML",
        template_content=_ATA_BODY.encode("utf-8"),
        export_format="PDF",
    )

    html_source = captured_html[0]
    assert "<p>Leandro, Gabriel</p>" in html_source
    assert "<li>Leandro enviará o nome do sistema</li>" in html_source
    assert "PENDING" not in html_source
    assert "<h2>Responsáveis</h2>" not in html_source
    assert "<ul></ul>" in html_source  # deliberações obrigatórias, mas sem itens


def test_html_template_uses_edited_list_section_over_generated_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_html = _capture_first_html(monkeypatch)

    render_document_export(
        title="Ata",
        sections={
            "data_reuniao": "2026-12-12",
            "participantes": "Leandro",
            "pauta": "Pauta",
            "deliberacoes": "- Aprovar o orçamento\n- Revisar o calendário",
        },
        extracted_fields={"deliberacoes": {"value": None, "status": "PENDING"}},
        fields_schema=_ATA_SCHEMA,
        template_format="HTML",
        template_content=_ATA_BODY.encode("utf-8"),
        export_format="PDF",
    )

    assert (
        "<ul><li>Aprovar o orçamento</li><li>Revisar o calendário</li></ul>" in captured_html[0]
    )


def test_fallback_html_renders_lists_and_skips_pending_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_html = _capture_first_html(monkeypatch)

    render_document_export(
        title="Ata",
        sections={
            "participantes": "Leandro\nGabriel",
            "deliberacoes": "[PENDING: Não ocorreram deliberações]",
        },
        extracted_fields={"participantes": {"value": ["Leandro", "Gabriel"]}},
        fields_schema=_ATA_SCHEMA,
        template_format=None,
        template_content=None,
        export_format="PDF",
    )

    assert "<h2>Participantes</h2><ul><li>Leandro</li><li>Gabriel</li></ul>" in captured_html[0]
    assert "PENDING" not in captured_html[0]
    assert "Deliberações" not in captured_html[0]


def test_fallback_html_renders_docx_without_template(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_html: list[str] = []

    def fake_run(args: list[str], **kwargs: object) -> CompletedProcess[str]:
        source = Path(args[-1])
        captured_html.append(source.read_text(encoding="utf-8"))
        source.with_suffix(".docx").write_bytes(b"PK-fallback-docx")
        return CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("docflow.tasks.document_export.subprocess.run", fake_run)

    rendered = render_document_export(
        title="Ofício 01",
        sections={"assunto": "Vistoria"},
        extracted_fields={"destinatario": {"value": "Secretaria de Obras"}},
        template_format=None,
        template_content=None,
        export_format="DOCX",
    )

    assert rendered == b"PK-fallback-docx"
    assert "<h1>Ofício 01</h1>" in captured_html[0]
    assert "Secretaria de Obras" in captured_html[0]


def test_libreoffice_failure_keeps_final_stderr_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run(args: list[str], **kwargs: object) -> CompletedProcess[str]:
        return CompletedProcess(
            args=args,
            returncode=1,
            stdout="",
            stderr=("Fontconfig warning\n" * 100)
            + "Error: no export filter for document.docx found",
        )

    monkeypatch.setattr("docflow.tasks.document_export.subprocess.run", fake_run)

    with pytest.raises(
        DocumentExportRenderError,
        match="Error: no export filter for document.docx found",
    ):
        render_document_export(
            title="Ata",
            sections={},
            extracted_fields={},
            template_format=None,
            template_content=None,
            export_format="DOCX",
        )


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


def test_render_document_export_error_handling(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(DocumentExportRenderError, match="não suportado"):
        render_document_export(
            title="Ata",
            sections={},
            extracted_fields={},
            template_format=None,
            template_content=None,
            export_format="TXT",
        )

    with pytest.raises(ValueError, match="positivo"):
        render_document_export(
            title="Ata",
            sections={},
            extracted_fields={},
            template_format=None,
            template_content=None,
            export_format="PDF",
            timeout_seconds=0,
        )

    with pytest.raises(DocumentExportRenderError, match="não pôde ser lido"):
        render_document_export(
            title="Ata",
            sections={},
            extracted_fields={},
            template_format="DOCX",
            template_content=b"not-a-zip",
            export_format="DOCX",
        )

    with pytest.raises(DocumentExportRenderError, match="HTML"):
        render_document_export(
            title="Ata",
            sections={},
            extracted_fields={},
            template_format="HTML",
            template_content=b"<h1>{{ campo_ausente }}</h1>",
            export_format="DOCX",
        )

    def raise_not_found(*args: object, **kwargs: object) -> CompletedProcess[str]:
        raise FileNotFoundError("soffice")

    monkeypatch.setattr("docflow.tasks.document_export.subprocess.run", raise_not_found)
    with pytest.raises(DocumentExportRenderError, match="LibreOffice não está instalado"):
        render_document_export(
            title="Ata",
            sections={"pauta": "Item 1"},
            extracted_fields={},
            template_format=None,
            template_content=None,
            export_format="DOCX",
        )

    def raise_timeout(*args: object, **kwargs: object) -> CompletedProcess[str]:
        raise subprocess.TimeoutExpired(cmd=["soffice"], timeout=10)

    monkeypatch.setattr("docflow.tasks.document_export.subprocess.run", raise_timeout)
    with pytest.raises(DocumentExportRenderError, match="tempo limite"):
        render_document_export(
            title="Ata",
            sections={"pauta": "Item 1"},
            extracted_fields={},
            template_format=None,
            template_content=None,
            export_format="DOCX",
            timeout_seconds=10,
        )


def test_document_export_celery_task_routing_and_limits() -> None:
    settings = Settings(
        libreoffice_binary="/usr/bin/soffice",
        libreoffice_timeout_seconds=180,
    )
    app = create_celery_app(settings)

    assert job_task_name(JobType.DOCUMENT_EXPORT.value) == DOCUMENT_EXPORT_TASK
    assert DOCUMENT_EXPORT_TASK == "docflow.tasks.cpu.export_document"
    assert DOCUMENT_EXPORT_TASK in app.tasks
    assert app.conf.docflow_libreoffice_binary == "/usr/bin/soffice"
    assert app.conf.docflow_libreoffice_timeout_seconds == 180

    task = app.tasks[DOCUMENT_EXPORT_TASK]
    assert task.soft_time_limit == 240.0
    assert task.time_limit == 300.0


def test_export_document_cpu_task_delegates_to_run_job_impl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        libreoffice_binary="/custom/soffice",
        libreoffice_timeout_seconds=123,
        celery_task_always_eager=True,
    )
    job_id = str(uuid4())
    inst_id = str(uuid4())
    captured: dict[str, object] = {}

    def fake_run_job(task: object, received_job_id: str, received_inst_id: str) -> dict[str, object]:
        captured["task"] = task
        captured["job_id"] = received_job_id
        captured["institution_id"] = received_inst_id
        return {"job_id": received_job_id, "status": "completed", "progress": 100}

    monkeypatch.setattr(jobs_task, "run_job_impl", fake_run_job)

    app = create_celery_app(settings)
    result = app.tasks[DOCUMENT_EXPORT_TASK].apply(args=[job_id, inst_id]).get()

    assert result == {"job_id": job_id, "status": "completed", "progress": 100}
    assert captured["job_id"] == job_id
    assert captured["institution_id"] == inst_id
    assert app.conf.docflow_libreoffice_binary == "/custom/soffice"
    assert app.conf.docflow_libreoffice_timeout_seconds == 123
