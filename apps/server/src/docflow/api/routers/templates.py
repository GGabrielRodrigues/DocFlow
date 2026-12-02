from __future__ import annotations

import base64
import binascii
from datetime import datetime
from io import BytesIO
from math import ceil
from typing import Any, Literal
from uuid import UUID, uuid4
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from jinja2 import Environment, TemplateError, meta
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from docflow.api.routers.auth import get_current_user
from docflow.api.schemas import APIRequestModel
from docflow.domain.templates import (
    TemplateBodyFormat,
    TemplateValidationError,
    TemplateVersionSequence,
    validate_fields_schema,
)
from docflow.infra.database.models import (
    AuditLogModel,
    TemplateModel,
    TemplateVersionModel,
    UserModel,
)

MAX_DOCX_BYTES = 10 * 1024 * 1024


class TemplateFieldDefinition(APIRequestModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=255)
    type: Literal["text", "date", "list"]
    required: bool = Field(strict=True)
    description: str | None = Field(default=None, max_length=1000)
    validation: dict[str, Any] = Field(default_factory=dict)


class TemplateVersionInput(APIRequestModel):
    fields_schema: list[TemplateFieldDefinition] = Field(min_length=1)
    body_format: TemplateBodyFormat
    body_content: str | None = Field(default=None, max_length=2_000_000)
    docx_base64: str | None = Field(default=None, max_length=14_000_000)

    @model_validator(mode="after")
    def validate_version(self) -> TemplateVersionInput:
        try:
            validate_fields_schema(
                [field.model_dump(mode="json", exclude_none=True) for field in self.fields_schema]
            )
        except TemplateValidationError as error:
            raise ValueError(str(error)) from error

        if self.body_format == TemplateBodyFormat.HTML:
            if not self.body_content or not self.body_content.strip() or self.docx_base64:
                raise ValueError("HTML exige body_content e não aceita docx_base64")
            try:
                parsed_template = Environment(autoescape=True).parse(self.body_content)
                undeclared = meta.find_undeclared_variables(parsed_template)
            except TemplateError as error:
                raise ValueError(f"Template HTML inválido: {error}") from error
            known_fields = {field.key for field in self.fields_schema}
            unknown_fields = undeclared - known_fields
            if unknown_fields:
                raise ValueError(
                    "O corpo referencia campos não definidos: " + ", ".join(sorted(unknown_fields))
                )
        elif self.body_content is not None or not self.docx_base64:
            raise ValueError("DOCX exige docx_base64 e não aceita body_content")
        else:
            content = _decode_docx(self.docx_base64)
            _validate_docx(content)
        return self

    def body_bytes(self) -> bytes:
        if self.body_format == TemplateBodyFormat.HTML:
            return str(self.body_content).encode("utf-8")
        return _decode_docx(str(self.docx_base64))


class CreateTemplateRequest(TemplateVersionInput):
    name: str = Field(min_length=1, max_length=255)
    category: str = Field(min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=2000)


class TemplateMetadataPatch(APIRequestModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    category: str | None = Field(default=None, min_length=1, max_length=50)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def require_changes(self) -> TemplateMetadataPatch:
        if not self.model_fields_set:
            raise ValueError("Informe ao menos um metadado para atualizar")
        for field in ("name", "category", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} não pode ser nulo")
        return self


class TemplateVersionResponse(BaseModel):
    id: UUID
    template_id: UUID
    version_number: int
    fields_schema: list[TemplateFieldDefinition]
    body_format: TemplateBodyFormat
    body_content: str | None
    docx_base64: str | None
    published_by_id: UUID | None
    created_at: datetime


class TemplateVersionSummary(BaseModel):
    id: UUID
    template_id: UUID
    version_number: int
    fields_schema: list[TemplateFieldDefinition]
    body_format: TemplateBodyFormat
    published_by_id: UUID | None
    created_at: datetime


class TemplateListItem(BaseModel):
    id: UUID
    institution_id: UUID | None
    name: str
    category: str
    description: str | None
    is_system_default: bool
    is_active: bool
    current_version_number: int
    created_at: datetime
    updated_at: datetime


class TemplateDetail(TemplateListItem):
    system_key: str | None
    current_version: TemplateVersionResponse


class TemplateListResponse(BaseModel):
    items: list[TemplateListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class TemplateVersionListResponse(BaseModel):
    template_id: UUID
    current_version_number: int
    items: list[TemplateVersionSummary]
    total: int
    page: int
    page_size: int
    total_pages: int


def _decode_docx(encoded: str) -> bytes:
    try:
        content = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ValueError("docx_base64 não contém Base64 válido") from error
    if len(content) > MAX_DOCX_BYTES:
        raise ValueError("O arquivo DOCX excede o limite de 10 MiB")
    return content


def _validate_docx(content: bytes) -> None:
    try:
        with ZipFile(BytesIO(content)) as archive:
            files = set(archive.namelist())
    except (BadZipFile, OSError) as error:
        raise ValueError("O conteúdo informado não é um arquivo DOCX válido") from error
    if "[Content_Types].xml" not in files or "word/document.xml" not in files:
        raise ValueError("O DOCX deve conter [Content_Types].xml e word/document.xml")


def create_templates_router(session_factory: sessionmaker[Session]) -> APIRouter:
    router = APIRouter(prefix="/templates", tags=["templates"])

    def set_tenant_context(db: Session, institution_id: str) -> None:
        if db.get_bind().dialect.name == "postgresql":
            db.execute(
                text("SELECT set_config('app.current_institution_id', :institution_id, true)"),
                {"institution_id": institution_id},
            )

    def require_admin(user: UserModel) -> None:
        if user.role.upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Somente administradores podem gerenciar modelos",
            )

    def get_template(
        db: Session,
        template_id: UUID,
        institution_id: str,
    ) -> TemplateModel:
        template = db.scalar(
            select(TemplateModel).where(
                TemplateModel.id == str(template_id),
                (
                    (TemplateModel.institution_id == institution_id)
                    | (TemplateModel.institution_id.is_(None))
                ),
            )
        )
        if template is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Modelo não encontrado",
            )
        return template

    def get_version(
        db: Session,
        template: TemplateModel,
        version_number: int,
    ) -> TemplateVersionModel:
        version = db.scalar(
            select(TemplateVersionModel).where(
                TemplateVersionModel.template_id == template.id,
                TemplateVersionModel.institution_id == template.institution_id,
                TemplateVersionModel.version_number == version_number,
            )
        )
        if version is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Versão do modelo não encontrada",
            )
        return version

    def ensure_template_visible(template: TemplateModel, user: UserModel) -> None:
        if not template.is_active and user.role.upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Modelo não encontrado",
            )

    def version_response(version: TemplateVersionModel) -> TemplateVersionResponse:
        body_content: str | None = None
        docx_base64: str | None = None
        if version.body_format == TemplateBodyFormat.HTML.value:
            body_content = version.body_content.decode("utf-8")
        else:
            docx_base64 = base64.b64encode(version.body_content).decode("ascii")
        return TemplateVersionResponse(
            id=UUID(version.id),
            template_id=UUID(version.template_id),
            version_number=version.version_number,
            fields_schema=[
                TemplateFieldDefinition.model_validate(field) for field in version.fields_schema
            ],
            body_format=TemplateBodyFormat(version.body_format),
            body_content=body_content,
            docx_base64=docx_base64,
            published_by_id=UUID(version.published_by_id) if version.published_by_id else None,
            created_at=version.created_at,
        )

    def version_summary(version: TemplateVersionModel) -> TemplateVersionSummary:
        return TemplateVersionSummary(
            id=UUID(version.id),
            template_id=UUID(version.template_id),
            version_number=version.version_number,
            fields_schema=[
                TemplateFieldDefinition.model_validate(field) for field in version.fields_schema
            ],
            body_format=TemplateBodyFormat(version.body_format),
            published_by_id=UUID(version.published_by_id) if version.published_by_id else None,
            created_at=version.created_at,
        )

    def list_item(template: TemplateModel) -> TemplateListItem:
        return TemplateListItem(
            id=UUID(template.id),
            institution_id=UUID(template.institution_id) if template.institution_id else None,
            name=template.name,
            category=template.category,
            description=template.description,
            is_system_default=template.is_system_default,
            is_active=template.is_active,
            current_version_number=template.current_version_number,
            created_at=template.created_at,
            updated_at=template.updated_at,
        )

    def detail_response(db: Session, template: TemplateModel) -> TemplateDetail:
        current_version = get_version(db, template, template.current_version_number)
        return TemplateDetail(
            **list_item(template).model_dump(),
            system_key=template.system_key,
            current_version=version_response(current_version),
        )

    def add_audit(
        db: Session,
        template: TemplateModel,
        user: UserModel,
        request: Request,
        action: str,
        details: dict[str, Any],
    ) -> None:
        db.add(
            AuditLogModel(
                institution_id=user.institution_id,
                user_id=user.id,
                action=action,
                resource_type="template",
                resource_id=template.id,
                details=details,
                ip_address=request.client.host if request.client else None,
            )
        )

    def create_version(
        db: Session,
        template: TemplateModel,
        payload: TemplateVersionInput,
        user: UserModel,
        version_number: int,
    ) -> TemplateVersionModel:
        version = TemplateVersionModel(
            id=str(uuid4()),
            template_id=template.id,
            institution_id=template.institution_id,
            published_by_id=user.id,
            version_number=version_number,
            fields_schema=[
                field.model_dump(mode="json", exclude_none=True) for field in payload.fields_schema
            ],
            body_format=payload.body_format.value,
            body_content=payload.body_bytes(),
        )
        db.add(version)
        template.current_version_number = version_number
        return version

    @router.get("", response_model=TemplateListResponse)
    def list_templates(
        current_user: UserModel = Depends(get_current_user),
        category: str | None = Query(default=None, min_length=1, max_length=50),
        include_inactive: bool = False,
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> TemplateListResponse:
        if include_inactive and current_user.role.upper() != "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Somente administradores podem listar modelos inativos",
            )
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            statement = select(TemplateModel).where(
                (TemplateModel.institution_id == current_user.institution_id)
                | (TemplateModel.institution_id.is_(None))
            )
            if category:
                statement = statement.where(TemplateModel.category == category)
            if not include_inactive:
                statement = statement.where(TemplateModel.is_active.is_(True))
            count = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
            templates = list(
                db.scalars(
                    statement.order_by(
                        TemplateModel.is_system_default.desc(),
                        TemplateModel.name,
                        TemplateModel.id,
                    )
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                ).all()
            )
            return TemplateListResponse(
                items=[list_item(template) for template in templates],
                total=count,
                page=page,
                page_size=page_size,
                total_pages=ceil(count / page_size),
            )

    @router.get("/{template_id}", response_model=TemplateDetail)
    def get_template_endpoint(
        template_id: UUID,
        current_user: UserModel = Depends(get_current_user),
    ) -> TemplateDetail:
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            template = get_template(db, template_id, current_user.institution_id)
            ensure_template_visible(template, current_user)
            return detail_response(db, template)

    @router.post("", response_model=TemplateDetail, status_code=status.HTTP_201_CREATED)
    def create_template(
        payload: CreateTemplateRequest,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> TemplateDetail:
        require_admin(current_user)
        name = payload.name.strip()
        category = payload.category.strip().upper()
        if not name or not category:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Nome e categoria não podem ficar vazios",
            )
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            duplicate = db.scalar(
                select(TemplateModel.id).where(
                    TemplateModel.institution_id == current_user.institution_id,
                    func.lower(TemplateModel.name) == name.lower(),
                )
            )
            if duplicate is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Já existe um modelo com esse nome na instituição",
                )
            template = TemplateModel(
                id=str(uuid4()),
                institution_id=current_user.institution_id,
                system_key=None,
                created_by_id=current_user.id,
                name=name,
                category=category,
                description=payload.description.strip() if payload.description else None,
                is_system_default=False,
                is_active=True,
                current_version_number=1,
            )
            db.add(template)
            try:
                db.flush()
                first_version = TemplateVersionSequence().publish_next()
                create_version(db, template, payload, current_user, first_version)
                add_audit(
                    db,
                    template,
                    current_user,
                    request,
                    "template.created",
                    {"version": 1, "category": category},
                )
                db.commit()
            except IntegrityError as error:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Já existe um modelo com esse nome na instituição",
                ) from error
            set_tenant_context(db, current_user.institution_id)
            db.refresh(template)
            return detail_response(db, template)

    @router.post(
        "/{template_id}/versions",
        response_model=TemplateVersionResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def publish_version(
        template_id: UUID,
        payload: TemplateVersionInput,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> TemplateVersionResponse:
        require_admin(current_user)
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            template = db.scalar(
                select(TemplateModel)
                .where(
                    TemplateModel.id == str(template_id),
                    (
                        (TemplateModel.institution_id == current_user.institution_id)
                        | (TemplateModel.institution_id.is_(None))
                    ),
                )
                .with_for_update()
            )
            if template is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Modelo não encontrado",
                )
            if template.is_system_default:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Modelos padrão do sistema não podem ser alterados",
                )
            next_version = TemplateVersionSequence(
                current_version_number=template.current_version_number,
                is_system_default=template.is_system_default,
            ).publish_next()
            version = create_version(db, template, payload, current_user, next_version)
            add_audit(
                db,
                template,
                current_user,
                request,
                "template.version_published",
                {"version": next_version},
            )
            try:
                db.commit()
            except IntegrityError as error:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Conflito ao publicar a nova versão do modelo",
                ) from error
            set_tenant_context(db, current_user.institution_id)
            db.refresh(version)
            return version_response(version)

    @router.get("/{template_id}/versions", response_model=TemplateVersionListResponse)
    def list_versions(
        template_id: UUID,
        current_user: UserModel = Depends(get_current_user),
        page: int = Query(default=1, ge=1),
        page_size: int = Query(default=20, ge=1, le=100),
    ) -> TemplateVersionListResponse:
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            template = get_template(db, template_id, current_user.institution_id)
            ensure_template_visible(template, current_user)
            base_statement = select(TemplateVersionModel).where(
                TemplateVersionModel.template_id == template.id,
                TemplateVersionModel.institution_id == template.institution_id,
            )
            total = db.scalar(select(func.count()).select_from(base_statement.subquery())) or 0
            versions = list(
                db.scalars(
                    base_statement.order_by(TemplateVersionModel.version_number.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                ).all()
            )
            return TemplateVersionListResponse(
                template_id=UUID(template.id),
                current_version_number=template.current_version_number,
                items=[version_summary(version) for version in versions],
                total=total,
                page=page,
                page_size=page_size,
                total_pages=ceil(total / page_size),
            )

    @router.get(
        "/{template_id}/versions/{version_number}",
        response_model=TemplateVersionResponse,
    )
    def get_version_endpoint(
        template_id: UUID,
        version_number: int,
        current_user: UserModel = Depends(get_current_user),
    ) -> TemplateVersionResponse:
        if version_number < 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="version_number deve ser maior que zero",
            )
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            template = get_template(db, template_id, current_user.institution_id)
            ensure_template_visible(template, current_user)
            return version_response(get_version(db, template, version_number))

    @router.patch("/{template_id}", response_model=TemplateDetail)
    def update_template(
        template_id: UUID,
        payload: TemplateMetadataPatch,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> TemplateDetail:
        require_admin(current_user)
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            template = get_template(db, template_id, current_user.institution_id)
            if template.is_system_default:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Metadados de modelos padrão do sistema são imutáveis",
                )
            changes: dict[str, Any] = {}
            for field in ("name", "category", "description", "is_active"):
                if field not in payload.model_fields_set:
                    continue
                value = getattr(payload, field)
                if field in ("name", "category") and value is not None:
                    value = value.strip()
                    if not value:
                        raise HTTPException(
                            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail=f"{field} não pode ficar vazio",
                        )
                    if field == "category":
                        value = value.upper()
                if field == "description" and value is not None:
                    value = value.strip() or None
                if field == "name":
                    duplicate = db.scalar(
                        select(TemplateModel.id).where(
                            TemplateModel.institution_id == current_user.institution_id,
                            func.lower(TemplateModel.name) == str(value).lower(),
                            TemplateModel.id != template.id,
                        )
                    )
                    if duplicate is not None:
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="Já existe um modelo com esse nome na instituição",
                        )
                setattr(template, field, value)
                changes[field] = value
            add_audit(
                db,
                template,
                current_user,
                request,
                "template.metadata_updated",
                changes,
            )
            try:
                db.commit()
            except IntegrityError as error:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Já existe um modelo com esse nome na instituição",
                ) from error
            set_tenant_context(db, current_user.institution_id)
            db.refresh(template)
            return detail_response(db, template)

    @router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
    def deactivate_template(
        template_id: UUID,
        request: Request,
        current_user: UserModel = Depends(get_current_user),
    ) -> Response:
        require_admin(current_user)
        with session_factory() as db:
            set_tenant_context(db, current_user.institution_id)
            template = get_template(db, template_id, current_user.institution_id)
            if template.is_system_default:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Modelos padrão do sistema não podem ser removidos",
                )
            if template.is_active:
                template.is_active = False
                add_audit(
                    db,
                    template,
                    current_user,
                    request,
                    "template.deactivated",
                    {"is_active": False},
                )
                db.commit()
            return Response(status_code=status.HTTP_204_NO_CONTENT)

    return router
