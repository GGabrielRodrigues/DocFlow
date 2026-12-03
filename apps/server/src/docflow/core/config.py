from functools import lru_cache
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_CORS_ORIGINS = ["http://localhost:8443", "http://127.0.0.1:8443"]


class Settings(BaseSettings):
    app_name: str = "docflow-api"
    app_version: str = "0.1.0"
    debug: bool = False
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8000
    database_url: str = Field(
        default="sqlite:///./docflow.db",
        validation_alias=AliasChoices("DOCFLOW_DATABASE_URL", "DATABASE_URL"),
    )

    # Origens do front autorizadas a chamar a API pelo navegador. Em produção o web e a API
    # são publicados em portas/domínios distintos. Variável: DOCFLOW_CORS_ALLOWED_ORIGINS,
    # separada por vírgulas (ex.: "https://app.exemplo.org,https://admin.exemplo.org").
    cors_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_CORS_ORIGINS),
        validation_alias=AliasChoices("DOCFLOW_CORS_ALLOWED_ORIGINS", "CORS_ALLOWED_ORIGINS"),
    )
    max_request_body_bytes: int = Field(
        default=16 * 1024 * 1024,
        gt=0,
        validation_alias=AliasChoices(
            "DOCFLOW_MAX_REQUEST_BODY_BYTES",
            "MAX_REQUEST_BODY_BYTES",
        ),
    )

    # Endereço público do front, usado nos links enviados por e-mail (convite e recuperação
    # de senha). Precisa ser absoluto: um link relativo não abre a partir do cliente de e-mail.
    web_base_url: str = Field(
        default="http://localhost:8443",
        validation_alias=AliasChoices("DOCFLOW_WEB_BASE_URL", "WEB_BASE_URL"),
    )

    # Os nomes sem prefixo (S3_*) são os usados no .env da raiz e no docker-compose.dev.yml.
    storage_endpoint: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DOCFLOW_STORAGE_ENDPOINT", "S3_INTERNAL_URL"),
    )
    # Endereço do Silo acessível pelo navegador, usado nas URLs assinadas (upload,
    # pré-visualização e download). Sem ele, usa o storage_endpoint.
    storage_public_endpoint: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DOCFLOW_STORAGE_PUBLIC_ENDPOINT", "S3_PUBLIC_ENDPOINT"),
    )
    storage_access_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DOCFLOW_STORAGE_ACCESS_KEY", "S3_ACCESS_KEY"),
    )
    storage_secret_key: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DOCFLOW_STORAGE_SECRET_KEY", "S3_SECRET_KEY"),
    )
    storage_region: str = "us-east-1"
    storage_bucket_media_raw: str = Field(
        default="media-raw",
        validation_alias=AliasChoices("DOCFLOW_STORAGE_BUCKET_MEDIA_RAW", "S3_BUCKET_MEDIA_RAW"),
    )
    storage_bucket_media_processed: str = Field(
        default="media-processed",
        validation_alias=AliasChoices(
            "DOCFLOW_STORAGE_BUCKET_MEDIA_PROCESSED", "S3_BUCKET_MEDIA_PROCESSED"
        ),
    )
    storage_bucket_documents: str = Field(
        default="documents",
        validation_alias=AliasChoices("DOCFLOW_STORAGE_BUCKET_DOCUMENTS", "S3_BUCKET_DOCUMENTS"),
    )
    ffprobe_binary: str = "ffprobe"
    ffprobe_timeout_seconds: float = 120
    ffmpeg_binary: str = "ffmpeg"
    ffmpeg_timeout_seconds: float = Field(default=14_400, gt=0)
    # Compressão de vídeo (WK-09), na fila `cpu`: tempo máximo do FFmpeg por job e
    # threads do encoder (0 deixa o FFmpeg decidir).
    compression_timeout_seconds: float = Field(default=14_400, gt=0)
    compression_threads: int = Field(default=2, ge=0)
    # Exportação de documentos DOCX/PDF (WK-10), na fila `cpu`: binário e timeout do LibreOffice.
    libreoffice_binary: str = Field(
        default="soffice",
        validation_alias=AliasChoices("DOCFLOW_LIBREOFFICE_BINARY", "LIBREOFFICE_BINARY"),
    )
    libreoffice_timeout_seconds: int = Field(
        default=300,
        gt=0,
        validation_alias=AliasChoices(
            "DOCFLOW_LIBREOFFICE_TIMEOUT_SECONDS", "LIBREOFFICE_TIMEOUT_SECONDS"
        ),
    )
    transcription_provider: str = Field(
        default="deepgram",
        validation_alias=AliasChoices(
            "DOCFLOW_TRANSCRIPTION_PROVIDER",
            "TRANSCRIPTION_PROVIDER",
        ),
    )
    deepgram_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("DOCFLOW_DEEPGRAM_API_KEY", "DEEPGRAM_API_KEY"),
    )
    deepgram_api_url: str = "https://api.deepgram.com/v1/listen"
    deepgram_model: str = "nova-3"
    deepgram_timeout_seconds: float = Field(default=600, gt=0)
    llm_provider: str = Field(
        default="gemini",
        validation_alias=AliasChoices("DOCFLOW_LLM_PROVIDER", "LLM_PROVIDER"),
    )
    gemini_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("DOCFLOW_GEMINI_API_KEY", "GEMINI_API_KEY"),
    )
    gemini_model: str = Field(
        default="gemini-3.5-flash-lite",
        validation_alias=AliasChoices("DOCFLOW_GEMINI_MODEL", "GEMINI_MODEL"),
    )
    llm_timeout_seconds: float = Field(
        default=120,
        gt=0,
        validation_alias=AliasChoices(
            "DOCFLOW_LLM_TIMEOUT_SECONDS",
            "LLM_TIMEOUT_SECONDS",
        ),
    )
    llm_max_retries: int = Field(
        default=2,
        ge=0,
        le=5,
        validation_alias=AliasChoices("DOCFLOW_LLM_MAX_RETRIES", "LLM_MAX_RETRIES"),
    )
    llm_max_output_tokens: int = Field(
        default=4096,
        ge=1,
        le=65536,
        validation_alias=AliasChoices(
            "DOCFLOW_LLM_MAX_OUTPUT_TOKENS",
            "LLM_MAX_OUTPUT_TOKENS",
        ),
    )

    # Cotas padrão por instituição (BE-20, RN-16). Valem quando a instituição não tem cota
    # própria (colunas quota_* em institutions). Transcrição e tokens renovam todo mês
    # (mês civil em UTC); armazenamento é o total de mídias gravadas.
    quota_transcription_minutes: int = Field(
        default=600,
        ge=0,
        validation_alias=AliasChoices(
            "DOCFLOW_QUOTA_TRANSCRIPTION_MINUTES", "QUOTA_TRANSCRIPTION_MINUTES"
        ),
    )
    quota_llm_tokens: int = Field(
        default=5_000_000,
        ge=0,
        validation_alias=AliasChoices("DOCFLOW_QUOTA_LLM_TOKENS", "QUOTA_LLM_TOKENS"),
    )
    quota_storage_gb: int = Field(
        default=100,
        ge=0,
        validation_alias=AliasChoices("DOCFLOW_QUOTA_STORAGE_GB", "QUOTA_STORAGE_GB"),
    )

    # SMTP / E-mail
    smtp_host: str = Field(
        default="localhost",
        validation_alias=AliasChoices("DOCFLOW_SMTP_HOST", "SMTP_HOST"),
    )
    smtp_port: int = Field(
        default=1025,
        validation_alias=AliasChoices("DOCFLOW_SMTP_PORT", "SMTP_PORT"),
    )
    smtp_user: str = Field(
        default="",
        validation_alias=AliasChoices("DOCFLOW_SMTP_USER", "SMTP_USER"),
    )
    smtp_password: str = Field(
        default="",
        validation_alias=AliasChoices("DOCFLOW_SMTP_PASSWORD", "SMTP_PASSWORD"),
    )
    smtp_from_email: str = Field(
        default="noreply@docflow.local",
        validation_alias=AliasChoices("DOCFLOW_SMTP_FROM_EMAIL", "SMTP_FROM_EMAIL"),
    )
    smtp_use_tls: bool = Field(
        default=False,
        validation_alias=AliasChoices("DOCFLOW_SMTP_USE_TLS", "SMTP_USE_TLS"),
    )
    smtp_use_ssl: bool = Field(
        default=False,
        validation_alias=AliasChoices("DOCFLOW_SMTP_USE_SSL", "SMTP_USE_SSL"),
    )
    smtp_timeout: float = Field(
        default=10.0,
        validation_alias=AliasChoices("DOCFLOW_SMTP_TIMEOUT", "SMTP_TIMEOUT"),
    )

    # Redis / Celery
    redis_url: str = Field(
        default="redis://localhost:6379/0",
        validation_alias=AliasChoices("DOCFLOW_REDIS_URL", "REDIS_URL"),
    )
    celery_broker_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DOCFLOW_CELERY_BROKER_URL", "CELERY_BROKER_URL"),
    )
    celery_result_backend: str | None = Field(
        default=None,
        validation_alias=AliasChoices("DOCFLOW_CELERY_RESULT_BACKEND", "CELERY_RESULT_BACKEND"),
    )
    celery_task_always_eager: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "DOCFLOW_CELERY_TASK_ALWAYS_EAGER", "CELERY_TASK_ALWAYS_EAGER"
        ),
    )
    celery_task_default_queue: str = Field(
        default="io",
        validation_alias=AliasChoices(
            "DOCFLOW_CELERY_TASK_DEFAULT_QUEUE", "CELERY_TASK_DEFAULT_QUEUE"
        ),
    )

    # JWT / Auth
    jwt_secret_key: str = Field(
        default="dev-only-jwt-secret-key-change-in-production-0123456789abcdef",
        validation_alias=AliasChoices("DOCFLOW_JWT_SECRET_KEY", "JWT_SECRET_KEY"),
    )
    jwt_algorithm: str = Field(
        default="HS256",
        validation_alias=AliasChoices("DOCFLOW_JWT_ALGORITHM", "JWT_ALGORITHM"),
    )
    jwt_access_token_expire_minutes: int = Field(
        default=15,
        validation_alias=AliasChoices(
            "DOCFLOW_JWT_ACCESS_TOKEN_EXPIRE_MINUTES", "JWT_ACCESS_TOKEN_EXPIRE_MINUTES"
        ),
    )
    jwt_refresh_token_expire_days: int = Field(
        default=7,
        validation_alias=AliasChoices(
            "DOCFLOW_JWT_REFRESH_TOKEN_EXPIRE_DAYS", "JWT_REFRESH_TOKEN_EXPIRE_DAYS"
        ),
    )
    password_reset_token_expire_minutes: int = Field(
        default=60,
        validation_alias=AliasChoices(
            "DOCFLOW_PASSWORD_RESET_TOKEN_EXPIRE_MINUTES",
            "PASSWORD_RESET_TOKEN_EXPIRE_MINUTES",
        ),
    )

    @field_validator("web_base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        items = value.split(",") if isinstance(value, str) else value
        if not isinstance(items, list | tuple):
            return items
        origins = [str(item).strip().rstrip("/") for item in items if str(item).strip()]
        if "*" in origins:
            raise ValueError("CORS com '*' não é permitido; liste as origens explicitamente")
        for origin in origins:
            parsed = urlsplit(origin)
            if (
                parsed.scheme not in {"http", "https"}
                or parsed.hostname is None
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or "?" in origin
                or "#" in origin
                or "*" in parsed.netloc
                or parsed.netloc.endswith(":")
                or any(character.isspace() for character in origin)
            ):
                raise ValueError(f"Origem CORS inválida: {origin!r}")
            try:
                _ = parsed.port
            except ValueError as error:
                raise ValueError(f"Origem CORS inválida: {origin!r}") from error
        return origins

    model_config = SettingsConfigDict(
        env_prefix="DOCFLOW_",
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
