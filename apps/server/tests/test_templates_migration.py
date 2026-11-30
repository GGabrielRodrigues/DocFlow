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
            version_id = connection.execute(
                text("SELECT id FROM template_versions LIMIT 1")
            ).scalar_one()
            with pytest.raises(IntegrityError, match="immutable"):
                connection.execute(
                    text("UPDATE template_versions SET version_number = 99 WHERE id = :id"),
                    {"id": version_id},
                )
    finally:
        engine.dispose()
