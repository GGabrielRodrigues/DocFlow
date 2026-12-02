import pytest

from docflow.domain.templates import (
    SYSTEM_DEFAULT_TEMPLATES,
    TemplateValidationError,
    TemplateVersionSequence,
    validate_fields_schema,
)


def test_system_defaults_have_valid_typed_fields_and_version_one_bodies() -> None:
    assert {item["system_key"] for item in SYSTEM_DEFAULT_TEMPLATES} == {
        "ATA",
        "OFICIO",
        "MEMORANDO",
        "PRESTACAO_CONTAS",
    }

    for template in SYSTEM_DEFAULT_TEMPLATES:
        validate_fields_schema(template["fields_schema"])
        assert template["body_format"] == "HTML"
        assert template["body_content"]

    meeting_template = next(
        template for template in SYSTEM_DEFAULT_TEMPLATES if template["system_key"] == "ATA"
    )
    meeting_field_keys = {field["key"] for field in meeting_template["fields_schema"]}
    assert {
        "participantes",
        "pauta",
        "deliberacoes",
        "responsaveis",
        "prazos",
        "encaminhamentos",
    } <= meeting_field_keys


def test_template_version_sequence_only_publishes_next_version() -> None:
    sequence = TemplateVersionSequence()
    assert sequence.publish_next() == 1
    assert sequence.publish_next() == 2
    assert sequence.current_version_number == 2

    with pytest.raises(TemplateValidationError, match="padrão do sistema"):
        TemplateVersionSequence(current_version_number=1, is_system_default=True).publish_next()

    with pytest.raises(TemplateValidationError, match="não negativo"):
        TemplateVersionSequence(current_version_number=-1)


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        (
            [
                {
                    "key": "data",
                    "label": "Data",
                    "type": "date",
                    "required": True,
                    "validation": {"min_date": "2025-02-30"},
                }
            ],
            "data válida",
        ),
        (
            [
                {
                    "key": "nome",
                    "label": "Nome",
                    "type": "text",
                    "required": True,
                    "validation": {"min_length": True},
                }
            ],
            "inteiro não negativo",
        ),
        (
            [
                {"key": "nome", "label": "Nome", "type": "text", "required": True},
                {"key": "nome", "label": "Outro", "type": "text", "required": False},
            ],
            "duplicada",
        ),
    ],
)
def test_field_schema_rejects_invalid_rules(
    fields: list[dict[str, object]],
    message: str,
) -> None:
    with pytest.raises(TemplateValidationError, match=message):
        validate_fields_schema(fields)
