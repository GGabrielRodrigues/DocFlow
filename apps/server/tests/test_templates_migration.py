import json
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError


def test_template_migration_seeds_defaults_and_enforces_immutable_versions(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "templates-migration.db"
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option(
        "sqlalchemy.url",
        f"sqlite:///{str(database_path).replace('\\', '/')}",
    )
    command.upgrade(config, "head")

    engine = create_engine(f"sqlite:///{str(database_path).replace('\\', '/')}")
    try:
        inspector = inspect(engine)
        assert "templates" in inspector.get_table_names()
        assert "template_versions" in inspector.get_table_names()
        with engine.connect() as connection:
            defaults = (
                connection.execute(
                    text("SELECT system_key FROM templates WHERE is_system_default = 1")
                )
                .scalars()
                .all()
            )
            assert set(defaults) == {"ATA", "OFICIO", "MEMORANDO", "PRESTACAO_CONTAS"}
            current_minutes_version = (
                connection.execute(
                    text(
                        "SELECT t.current_version_number, v.fields_schema "
                        "FROM templates AS t "
                        "JOIN template_versions AS v ON v.template_id = t.id "
                        "AND v.version_number = t.current_version_number "
                        "WHERE t.system_key = 'ATA'"
                    )
                )
                .mappings()
                .one()
            )
            assert current_minutes_version["current_version_number"] == 2
            minutes_fields = json.loads(current_minutes_version["fields_schema"])
            assert {
                "responsaveis",
                "prazos",
                "encaminhamentos",
            } <= {field["key"] for field in minutes_fields}
            version_id = connection.execute(
                text("SELECT id FROM template_versions LIMIT 1")
            ).scalar_one()
            with pytest.raises(IntegrityError, match="immutable"):
                connection.execute(
                    text("UPDATE template_versions SET version_number = 99 WHERE id = :id"),
                    {"id": version_id},
                )
        command.downgrade(config, "0010_document_approval_workflow")
        with engine.connect() as connection:
            rolled_back_version = connection.execute(
                text("SELECT current_version_number FROM templates WHERE system_key = 'ATA'")
            ).scalar_one()
            assert rolled_back_version == 1
            assert (
                connection.execute(
                    text(
                        "SELECT COUNT(*) FROM template_versions AS v "
                        "JOIN templates AS t ON t.id = v.template_id "
                        "WHERE t.system_key = 'ATA'"
                    )
                ).scalar_one()
                == 1
            )
    finally:
        engine.dispose()
