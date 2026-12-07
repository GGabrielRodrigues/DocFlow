from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Any


class TemplateFieldType(StrEnum):
    TEXT = "text"
    DATE = "date"
    LIST = "list"


class TemplateBodyFormat(StrEnum):
    HTML = "HTML"
    DOCX = "DOCX"


class TemplateValidationError(ValueError):
    pass


class TemplateVersionImmutableError(RuntimeError):
    pass


@dataclass
class TemplateVersionSequence:
    current_version_number: int = 0
    is_system_default: bool = False

    def __post_init__(self) -> None:
        if (
            isinstance(self.current_version_number, bool)
            or not isinstance(self.current_version_number, int)
            or self.current_version_number < 0
        ):
            raise TemplateValidationError(
                "A versão atual do modelo deve ser um inteiro não negativo"
            )

    def publish_next(self) -> int:
        if self.is_system_default:
            raise TemplateValidationError(
                "Modelos padrão do sistema não aceitam novas versões institucionais"
            )
        self.current_version_number += 1
        return self.current_version_number


_FIELD_KEY = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_FIELD_RULES: dict[TemplateFieldType, frozenset[str]] = {
    TemplateFieldType.TEXT: frozenset({"min_length", "max_length", "pattern"}),
    TemplateFieldType.DATE: frozenset({"min_date", "max_date"}),
    TemplateFieldType.LIST: frozenset({"min_items", "max_items", "item_pattern"}),
}


def _validate_text_rules(key: str, validation: dict[str, Any]) -> None:
    _validate_integer_rule(key, validation, "min_length")
    _validate_integer_rule(key, validation, "max_length")
    if (
        "min_length" in validation
        and "max_length" in validation
        and validation["min_length"] > validation["max_length"]
    ):
        raise TemplateValidationError(f"Campo {key}: min_length excede max_length")
    _validate_pattern(key, validation, "pattern")


def _validate_date_bound(key: str, validation: dict[str, Any], rule: str) -> None:
    if rule not in validation:
        return
    value = validation[rule]
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise TemplateValidationError(f"Campo {key}: {rule} deve usar o formato YYYY-MM-DD")
    if _is_invalid_iso_date(value):
        raise TemplateValidationError(
            f"Campo {key}: {rule} deve ser uma data válida no formato YYYY-MM-DD"
        )


def _validate_date_rules(key: str, validation: dict[str, Any]) -> None:
    _validate_date_bound(key, validation, "min_date")
    _validate_date_bound(key, validation, "max_date")
    if (
        "min_date" in validation
        and "max_date" in validation
        and validation["min_date"] > validation["max_date"]
    ):
        raise TemplateValidationError(f"Campo {key}: min_date excede max_date")


def _validate_list_rules(key: str, validation: dict[str, Any]) -> None:
    _validate_integer_rule(key, validation, "min_items")
    _validate_integer_rule(key, validation, "max_items")
    if (
        "min_items" in validation
        and "max_items" in validation
        and validation["min_items"] > validation["max_items"]
    ):
        raise TemplateValidationError(f"Campo {key}: min_items excede max_items")
    _validate_pattern(key, validation, "item_pattern")


_SCHEMA_RULE_VALIDATORS = {
    TemplateFieldType.TEXT: _validate_text_rules,
    TemplateFieldType.DATE: _validate_date_rules,
    TemplateFieldType.LIST: _validate_list_rules,
}

_VALID_FIELD_TYPES = frozenset(item.value for item in TemplateFieldType)


def _validate_single_field_schema(index: int, field: dict[str, Any], keys: set[str]) -> None:
    key = field.get("key")
    label = field.get("label")
    field_type = field.get("type")
    required = field.get("required")
    validation = field.get("validation", {})

    if not isinstance(key, str) or not _FIELD_KEY.fullmatch(key):
        raise TemplateValidationError(
            f"Campo {index + 1}: key deve usar snake_case ASCII e começar com letra"
        )
    if key in keys:
        raise TemplateValidationError(f"Chave de campo duplicada: {key}")
    keys.add(key)
    if not isinstance(label, str) or not label.strip():
        raise TemplateValidationError(f"Campo {key}: label é obrigatório")
    if field_type not in _VALID_FIELD_TYPES:
        raise TemplateValidationError(f"Campo {key}: tipo não suportado")
    if not isinstance(required, bool):
        raise TemplateValidationError(f"Campo {key}: required deve ser booleano")
    if not isinstance(validation, dict):
        raise TemplateValidationError(f"Campo {key}: validation deve ser um objeto")

    field_enum = TemplateFieldType(field_type)
    unknown_rules = set(validation) - _FIELD_RULES[field_enum]
    if unknown_rules:
        raise TemplateValidationError(
            f"Campo {key}: regra(s) não suportada(s) para {field_type}: "
            f"{', '.join(sorted(unknown_rules))}"
        )

    _SCHEMA_RULE_VALIDATORS[field_enum](key, validation)


def validate_fields_schema(fields: list[dict[str, Any]]) -> None:
    if not fields:
        raise TemplateValidationError("O modelo deve definir ao menos um campo")

    keys: set[str] = set()
    for index, field in enumerate(fields):
        _validate_single_field_schema(index, field, keys)


def _validate_integer_rule(key: str, rules: dict[str, Any], rule: str) -> None:
    if rule not in rules:
        return
    value = rules[rule]
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise TemplateValidationError(f"Campo {key}: {rule} deve ser inteiro não negativo")


def _validate_pattern(key: str, rules: dict[str, Any], rule: str) -> None:
    if rule not in rules:
        return
    pattern = rules[rule]
    if not isinstance(pattern, str) or len(pattern) > 256:
        raise TemplateValidationError(f"Campo {key}: {rule} deve ser uma expressão curta")
    try:
        re.compile(pattern)
    except re.error as error:
        raise TemplateValidationError(f"Campo {key}: {rule} é inválido") from error


def _validate_text_value(
    key: str, _field: dict[str, Any], value: Any, validation: dict[str, Any]
) -> None:
    if not isinstance(value, str) or not value.strip():
        raise TemplateValidationError(f"Campo {key}: informe um texto não vazio")
    if "min_length" in validation and len(value) < validation["min_length"]:
        raise TemplateValidationError(f"Campo {key}: texto menor que o mínimo permitido")
    if "max_length" in validation and len(value) > validation["max_length"]:
        raise TemplateValidationError(f"Campo {key}: texto maior que o máximo permitido")
    pattern = validation.get("pattern")
    if pattern is not None and re.fullmatch(pattern, value) is None:
        raise TemplateValidationError(f"Campo {key}: texto não corresponde ao formato esperado")


def _validate_date_value(
    key: str, _field: dict[str, Any], value: Any, validation: dict[str, Any]
) -> None:
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
        or _is_invalid_iso_date(value)
    ):
        raise TemplateValidationError(f"Campo {key}: informe uma data válida em YYYY-MM-DD")
    if "min_date" in validation and value < validation["min_date"]:
        raise TemplateValidationError(f"Campo {key}: data anterior ao mínimo permitido")
    if "max_date" in validation and value > validation["max_date"]:
        raise TemplateValidationError(f"Campo {key}: data posterior ao máximo permitido")


def _validate_list_value(
    key: str, field: dict[str, Any], value: Any, validation: dict[str, Any]
) -> None:
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item.strip() for item in value
    ):
        raise TemplateValidationError(f"Campo {key}: informe uma lista de textos não vazios")
    if field.get("required") and not value:
        raise TemplateValidationError(f"Campo {key}: a lista não pode ficar vazia")
    if "min_items" in validation and len(value) < validation["min_items"]:
        raise TemplateValidationError(f"Campo {key}: lista menor que o mínimo permitido")
    if "max_items" in validation and len(value) > validation["max_items"]:
        raise TemplateValidationError(f"Campo {key}: lista maior que o máximo permitido")
    pattern = validation.get("item_pattern")
    if pattern is not None and any(re.fullmatch(pattern, item) is None for item in value):
        raise TemplateValidationError(f"Campo {key}: um item não corresponde ao formato esperado")


_FIELD_VALUE_VALIDATORS = {
    TemplateFieldType.TEXT: _validate_text_value,
    TemplateFieldType.DATE: _validate_date_value,
    TemplateFieldType.LIST: _validate_list_value,
}


def validate_field_value(field: dict[str, Any], value: Any) -> None:
    key = field["key"]
    field_type = TemplateFieldType(field["type"])
    validation = field.get("validation", {})
    _FIELD_VALUE_VALIDATORS[field_type](key, field, value, validation)


def _is_invalid_iso_date(value: str) -> bool:
    try:
        date.fromisoformat(value)
    except ValueError:
        return True
    return False


SYSTEM_DEFAULT_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "system_key": "ATA",
        "name": "Ata de reunião",
        "category": "ATA",
        "description": "Modelo padrão para registro de reuniões e deliberações.",
        "fields_schema": [
            {"key": "data_reuniao", "label": "Data da reunião", "type": "date", "required": True},
            {
                "key": "participantes",
                "label": "Participantes",
                "type": "list",
                "required": True,
                "validation": {"min_items": 1},
            },
            {"key": "pauta", "label": "Pauta", "type": "text", "required": True},
            {
                "key": "deliberacoes",
                "label": "Deliberações",
                "type": "list",
                "required": True,
                "validation": {"min_items": 1},
            },
            {"key": "responsaveis", "label": "Responsáveis", "type": "list", "required": False},
            {"key": "prazos", "label": "Prazos", "type": "list", "required": False},
            {
                "key": "encaminhamentos",
                "label": "Encaminhamentos",
                "type": "list",
                "required": False,
            },
        ],
        "body_format": "HTML",
        "body_content": (
            "<h1>Ata de reunião</h1><p>Data: {{ data_reuniao }}</p>"
            "<h2>Participantes</h2><p>{{ participantes | join(', ') }}</p>"
            "<h2>Pauta</h2><p>{{ pauta }}</p><h2>Deliberações</h2>"
            "<ul>{% for item in deliberacoes %}<li>{{ item }}</li>{% endfor %}</ul>"
            "{% if responsaveis %}<h2>Responsáveis</h2><ul>"
            "{% for item in responsaveis %}<li>{{ item }}</li>{% endfor %}</ul>{% endif %}"
            "{% if prazos %}<h2>Prazos</h2><ul>"
            "{% for item in prazos %}<li>{{ item }}</li>{% endfor %}</ul>{% endif %}"
            "{% if encaminhamentos %}<h2>Encaminhamentos</h2><ul>"
            "{% for item in encaminhamentos %}<li>{{ item }}</li>{% endfor %}</ul>{% endif %}"
        ),
    },
    {
        "system_key": "OFICIO",
        "name": "Ofício",
        "category": "OFICIO",
        "description": "Modelo padrão de comunicação oficial.",
        "fields_schema": [
            {"key": "numero", "label": "Número", "type": "text", "required": True},
            {"key": "data", "label": "Data", "type": "date", "required": True},
            {"key": "destinatario", "label": "Destinatário", "type": "text", "required": True},
            {"key": "assunto", "label": "Assunto", "type": "text", "required": True},
            {"key": "corpo", "label": "Corpo", "type": "text", "required": True},
        ],
        "body_format": "HTML",
        "body_content": (
            "<p>Ofício nº {{ numero }}</p><p>{{ data }}</p>"
            "<p>À(ao) {{ destinatario }}</p><p>Assunto: {{ assunto }}</p>"
            "<p>{{ corpo }}</p>"
        ),
    },
    {
        "system_key": "MEMORANDO",
        "name": "Memorando",
        "category": "MEMORANDO",
        "description": "Modelo padrão de comunicação administrativa interna.",
        "fields_schema": [
            {"key": "numero", "label": "Número", "type": "text", "required": True},
            {"key": "data", "label": "Data", "type": "date", "required": True},
            {"key": "destinatario", "label": "Destinatário", "type": "text", "required": True},
            {"key": "remetente", "label": "Remetente", "type": "text", "required": True},
            {"key": "assunto", "label": "Assunto", "type": "text", "required": True},
            {"key": "corpo", "label": "Corpo", "type": "text", "required": True},
        ],
        "body_format": "HTML",
        "body_content": (
            "<h1>Memorando nº {{ numero }}</h1><p>Data: {{ data }}</p>"
            "<p>Para: {{ destinatario }}</p><p>De: {{ remetente }}</p>"
            "<p>Assunto: {{ assunto }}</p><p>{{ corpo }}</p>"
        ),
    },
    {
        "system_key": "PRESTACAO_CONTAS",
        "name": "Prestação de contas",
        "category": "PRESTACAO_CONTAS",
        "description": "Modelo padrão para relatório de prestação de contas.",
        "fields_schema": [
            {
                "key": "periodo_inicio",
                "label": "Início do período",
                "type": "date",
                "required": True,
            },
            {"key": "periodo_fim", "label": "Fim do período", "type": "date", "required": True},
            {"key": "responsavel", "label": "Responsável", "type": "text", "required": True},
            {
                "key": "despesas",
                "label": "Despesas",
                "type": "list",
                "required": True,
                "validation": {"min_items": 1},
            },
            {"key": "observacoes", "label": "Observações", "type": "text", "required": False},
        ],
        "body_format": "HTML",
        "body_content": (
            "<h1>Prestação de contas</h1>"
            "<p>Período: {{ periodo_inicio }} a {{ periodo_fim }}</p>"
            "<p>Responsável: {{ responsavel }}</p><h2>Despesas</h2>"
            "<ul>{% for item in despesas %}<li>{{ item }}</li>{% endfor %}</ul>"
            "<p>{{ observacoes }}</p>"
        ),
    },
)
