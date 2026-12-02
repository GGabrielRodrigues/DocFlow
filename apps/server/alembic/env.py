from alembic import context
from sqlalchemy import engine_from_config, pool

from docflow.core.config import get_settings
from docflow.infra.database.models import Base

config = context.config

# Sem URL explícita (ex.: testes que chamam set_main_option), usa a mesma URL da aplicação
# (DOCFLOW_DATABASE_URL ou DATABASE_URL); o valor do alembic.ini é só o padrão SQLite local.
ALEMBIC_INI_DEFAULT_URL = "sqlite:///./docflow.db"
if config.get_main_option("sqlalchemy.url") == ALEMBIC_INI_DEFAULT_URL:
    # O alembic guarda o valor num ConfigParser, que interpreta "%" como interpolação:
    # senhas codificadas na URL (ex.: %40 para "@") precisam do "%" escapado.
    config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
