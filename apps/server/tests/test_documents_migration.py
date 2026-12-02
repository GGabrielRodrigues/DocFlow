from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from docflow.domain.documents import DocumentStatus
from docflow.infra.database.models import (
    DocumentModel,
    DocumentVersionModel,
    InstitutionModel,
    UserModel,
)


def test_document_migration_creates_consent_and_immutable_versions(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "documents-migration.db"
    database_url = f"sqlite:///{str(database_path).replace('\\', '/')}"
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")

    engine = create_engine(database_url)
    institution_id = str(uuid4())
    user_id = str(uuid4())
    document_id = str(uuid4())
    try:
        with Session(engine) as db:
            institution = InstitutionModel(
                id=institution_id,
                name="Instituição",
                institution_type="SCHOOL",
                cnpj="11222333000181",
                email="institution@example.com",
            )
            user = UserModel(
                id=user_id,
                institution_id=institution_id,
                name="Admin",
                email="admin@example.com",
                password_hash="test",
                role="ADMIN",
                status="ACTIVE",
            )
            document = DocumentModel(
                id=document_id,
                institution_id=institution_id,
                author_id=user_id,
                title="Documento",
                status=DocumentStatus.DRAFT.value,
                current_version_number=1,
            )
            version = DocumentVersionModel(
                id=str(uuid4()),
                institution_id=institution_id,
                document_id=document_id,
                editor_id=user_id,
                version_number=1,
                title="Documento",
                sections={"pauta": "Pauta"},
                extracted_fields={},
                status=DocumentStatus.DRAFT.value,
                change_type="CREATED",
            )
            db.add_all([institution, user, document, version])
            db.commit()
            assert institution.ai_processing_enabled is False
            assert institution.allow_author_self_approval is False
            db.add(
                DocumentVersionModel(
                    id=str(uuid4()),
                    institution_id=institution_id,
                    document_id=document_id,
                    editor_id=user_id,
                    version_number=2,
                    title="Documento",
                    sections={"pauta": "Pauta"},
                    extracted_fields={},
                    status=DocumentStatus.IN_VALIDATION.value,
                    change_type="STATUS_CHANGED",
                )
            )
            db.commit()

        with pytest.raises(IntegrityError, match="immutable"):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE document_versions SET title = 'Alterado' WHERE document_id = :id"),
                    {"id": document_id},
                )
        with pytest.raises(IntegrityError, match="immutable"):
            with engine.begin() as connection:
                connection.execute(
                    text("DELETE FROM document_versions WHERE document_id = :id"),
                    {"id": document_id},
                )
    finally:
        engine.dispose()
