from __future__ import annotations

import html
import os
import re
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4
from zipfile import BadZipFile

from celery import Task
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from jinja2 import Environment, StrictUndefined
from jinja2.exceptions import TemplateError

from docflow.domain.document_generation import is_field_placeholder_section

_DOCX_PLACEHOLDER = re.compile(r"{{\s*([A-Za-z_][A-Za-z0-9_]*)\s*}}")
_LIST_BULLET = re.compile(r"^\s*[-•*]\s*")
_MAX_LIBREOFFICE_TIMEOUT_SECONDS = 300


class DocumentExportRenderError(RuntimeError):
    pass


def _display_value(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(str(item) for item in value)
    return str(value)


class FieldList(list[str]):
    """Lista de um campo do modelo: iterável no `{% for %}`, legível em `{{ campo }}`."""

    def __str__(self) -> str:
        return ", ".join(self)


def _split_list_section(content: str) -> FieldList:
    return FieldList(
        item
        for item in (_LIST_BULLET.sub("", line).strip() for line in content.splitlines())
        if item
    )


def _render_context(
    *,
    title: str,
    sections: dict[str, str],
    extracted_fields: dict[str, Any],
    fields_schema: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Monta o contexto dos modelos a partir do conteúdo editado do documento.

    As seções são a fonte da verdade (refletem as edições do usuário); campos do
    tipo lista continuam listas, para que `{% for %}` e `join` iterem itens e não
    caracteres. Marcadores internos de campo pendente viram valores vazios.
    """
    list_keys = {
        str(field.get("key")) for field in fields_schema or [] if field.get("type") == "list"
    }
    for key, field in extracted_fields.items():
        value = field.get("value") if isinstance(field, dict) else field
        if isinstance(value, list):
            list_keys.add(key)

    context: dict[str, Any] = {}
    for key, content in sections.items():
        if is_field_placeholder_section(content):
            context[key] = FieldList() if key in list_keys else ""
        elif key in list_keys:
            context[key] = _split_list_section(content)
        else:
            context[key] = content

    for key, field in extracted_fields.items():
        if key in context:
            continue
        value = field.get("value") if isinstance(field, dict) else field
        if value is None:
            context[key] = FieldList() if key in list_keys else ""
        elif isinstance(value, list):
            context[key] = FieldList(str(item) for item in value)
        else:
            context[key] = str(value)

    for field in fields_schema or []:
        key = str(field.get("key"))
        context.setdefault(key, FieldList() if key in list_keys else "")

    context["title"] = title
    return context


def _fallback_html(
    title: str,
    sections: dict[str, str],
    context: dict[str, Any],
    labels: dict[str, str],
) -> str:
    parts = [
        "<!doctype html><html><head><meta charset=\"utf-8\"></head><body>",
        f"<h1>{html.escape(title)}</h1>",
    ]
    keys = list(sections) + [key for key in context if key not in sections and key != "title"]
    for key in keys:
        value = context.get(key)
        if not value:
            continue
        label = html.escape(labels.get(key) or key.replace("_", " ").capitalize())
        if isinstance(value, list):
            items = "".join(f"<li>{html.escape(str(item))}</li>" for item in value)
            parts.append(f"<h2>{label}</h2><ul>{items}</ul>")
        else:
            paragraphs = "<br>".join(html.escape(line) for line in str(value).splitlines())
            parts.append(f"<h2>{label}</h2><p>{paragraphs}</p>")
    parts.append("</body></html>")
    return "".join(parts)


def _replace_paragraph_placeholders(paragraph: Any, context: dict[str, Any]) -> None:
    source = paragraph.text

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in context:
            raise DocumentExportRenderError(
                f"O modelo DOCX referencia o campo inexistente '{key}'"
            )
        return _display_value(context[key])

    rendered = _DOCX_PLACEHOLDER.sub(replace, source)
    if rendered == source:
        return
    if paragraph.runs:
        paragraph.runs[0].text = rendered
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(rendered)


def _replace_container_placeholders(container: Any, context: dict[str, Any]) -> None:
    for paragraph in container.paragraphs:
        _replace_paragraph_placeholders(paragraph, context)
    for table in container.tables:
        for row in table.rows:
            for cell in row.cells:
                _replace_container_placeholders(cell, context)


def _render_docx_template(
    template_content: bytes,
    context: dict[str, Any],
) -> bytes:
    try:
        document = Document(BytesIO(template_content))
    except (BadZipFile, PackageNotFoundError, ValueError) as error:
        raise DocumentExportRenderError("O modelo DOCX não pôde ser lido") from error

    _replace_container_placeholders(document, context)
    for section in document.sections:
        _replace_container_placeholders(section.header, context)
        _replace_container_placeholders(section.footer, context)

    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _convert_with_libreoffice(
    source: Path,
    output_format: str,
    *,
    binary: str,
    timeout_seconds: int,
) -> Path:
    profile = source.parent / f"lo-profile-{uuid4()}"
    output_path = source.with_suffix(f".{output_format}")
    output_filter = (
        "pdf:writer_pdf_Export"
        if output_format == "pdf"
        else "docx:Office Open XML Text"
    )
    cache_directory = source.parent / "cache"
    config_directory = source.parent / "config"
    cache_directory.mkdir(exist_ok=True)
    config_directory.mkdir(exist_ok=True)
    environment = os.environ.copy()
    environment.update(
        {
            "HOME": str(source.parent),
            "XDG_CACHE_HOME": str(cache_directory),
            "XDG_CONFIG_HOME": str(config_directory),
        }
    )
    try:
        result = subprocess.run(
            [
                binary,
                "--headless",
                "--nologo",
                "--nodefault",
                "--nolockcheck",
                "--norestore",
                f"-env:UserInstallation={profile.as_uri()}",
                "--convert-to",
                output_filter,
                "--outdir",
                str(source.parent),
                str(source),
            ],
            capture_output=True,
            check=False,
            text=True,
            timeout=timeout_seconds,
            env=environment,
        )
    except FileNotFoundError as error:
        raise DocumentExportRenderError(
            "LibreOffice não está instalado no worker de exportação"
        ) from error
    except subprocess.TimeoutExpired as error:
        raise DocumentExportRenderError(
            "A conversão do documento excedeu o tempo limite"
        ) from error

    if result.returncode != 0 or not output_path.is_file():
        detail = "\n".join(
            output.strip()
            for output in (result.stdout, result.stderr)
            if output.strip()
        )
        raise DocumentExportRenderError(
            f"LibreOffice falhou ao converter o documento: {detail[-1000:]}"
        )
    return output_path


def render_document_export(
    *,
    title: str,
    sections: dict[str, str],
    extracted_fields: dict[str, Any],
    template_format: str | None,
    fields_schema: list[dict[str, Any]] | None = None,
    template_content: bytes | None,
    export_format: str,
    libreoffice_binary: str = "soffice",
    timeout_seconds: int = _MAX_LIBREOFFICE_TIMEOUT_SECONDS,
) -> bytes:
    if export_format not in {"DOCX", "PDF"}:
        raise DocumentExportRenderError("Formato de exportação não suportado")
    if timeout_seconds < 1:
        raise ValueError("O tempo limite do LibreOffice deve ser positivo")

    context = _render_context(
        title=title,
        sections=sections,
        extracted_fields=extracted_fields,
        fields_schema=fields_schema,
    )
    if template_format == "DOCX":
        if template_content is None:
            raise DocumentExportRenderError("O modelo DOCX não contém arquivo")
        rendered_docx = _render_docx_template(template_content, context)
    else:
        if template_format not in {None, "HTML"}:
            raise DocumentExportRenderError("Formato de modelo não suportado")
        if template_content is None:
            labels = {
                str(field.get("key")): str(field.get("label") or "")
                for field in fields_schema or []
            }
            rendered_html = _fallback_html(title, sections, context, labels)
        else:
            environment = Environment(autoescape=True, undefined=StrictUndefined)
            try:
                rendered_html = environment.from_string(
                    template_content.decode("utf-8")
                ).render(context)
            except (UnicodeDecodeError, TemplateError) as error:
                raise DocumentExportRenderError(
                    "O modelo HTML do documento não pôde ser renderizado"
                ) from error

        with TemporaryDirectory(prefix="docflow-export-") as temporary_directory:
            html_path = Path(temporary_directory) / "document.html"
            html_path.write_text(rendered_html, encoding="utf-8")
            rendered_docx_path = _convert_with_libreoffice(
                html_path,
                "docx",
                binary=libreoffice_binary,
                timeout_seconds=timeout_seconds,
            )
            rendered_docx = rendered_docx_path.read_bytes()

    if export_format == "DOCX":
        return rendered_docx

    with TemporaryDirectory(prefix="docflow-export-") as temporary_directory:
        docx_path = Path(temporary_directory) / "document.docx"
        docx_path.write_bytes(rendered_docx)
        pdf_path = _convert_with_libreoffice(
            docx_path,
            "pdf",
            binary=libreoffice_binary,
            timeout_seconds=timeout_seconds,
        )
        return pdf_path.read_bytes()


def export_document_impl(self: Task, job_id: str, institution_id: str) -> dict[str, Any]:
    """Task dedicada na fila `cpu` para exportação DOCX/PDF (WK-10)."""
    from docflow.tasks.jobs import run_job_impl

    return run_job_impl(self, job_id, institution_id)
