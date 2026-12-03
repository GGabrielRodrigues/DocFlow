data "infisical_secrets" "databases_secrets" {
  env_slug     = "prod"
  workspace_id = var.infisical_workspace_id
  folder_path  = "/databases"
}

data "infisical_secrets" "apps_secrets" {
  env_slug     = "prod"
  workspace_id = var.infisical_workspace_id
  folder_path  = "/apps"
}

module "apps_env" {
  source = "./modules/env_base"

  # Web (apps/web/Dockerfile)
  web_image_tag = var.web_image_tag != "" ? var.web_image_tag : data.infisical_secrets.apps_secrets.secrets["web_image_tag"].value

  # Server (apps/server/Dockerfile -> API + Workers Celery)
  server_image_tag       = var.server_image_tag != "" ? var.server_image_tag : data.infisical_secrets.apps_secrets.secrets["server_image_tag"].value
  jwt_secret_key         = data.infisical_secrets.apps_secrets.secrets["jwt_secret_key"].value
  cors_allowed_origins   = data.infisical_secrets.apps_secrets.secrets["cors_allowed_origins"].value
  transcription_provider = data.infisical_secrets.apps_secrets.secrets["transcription_provider"].value
  deepgram_api_key       = data.infisical_secrets.apps_secrets.secrets["deepgram_api_key"].value
  llm_provider           = data.infisical_secrets.apps_secrets.secrets["llm_provider"].value
  gemini_api_key         = data.infisical_secrets.apps_secrets.secrets["gemini_api_key"].value
  # Opcional no Infisical (/apps/gemini_model): trocar de modelo sem novo build quando o Google aposenta um.
  gemini_model = try(data.infisical_secrets.apps_secrets.secrets["gemini_model"].value, "gemini-3.5-flash-lite")

  # SMTP (opcionais em /apps): sem eles, vale o padrão de desenvolvimento (localhost:1025).
  smtp_host       = try(data.infisical_secrets.apps_secrets.secrets["smtp_host"].value, "localhost")
  smtp_port       = try(data.infisical_secrets.apps_secrets.secrets["smtp_port"].value, "1025")
  smtp_user       = try(data.infisical_secrets.apps_secrets.secrets["smtp_user"].value, "")
  smtp_password   = try(data.infisical_secrets.apps_secrets.secrets["smtp_password"].value, "") # gitleaks:allow
  smtp_from_email = try(data.infisical_secrets.apps_secrets.secrets["smtp_from_email"].value, "noreply@docflow.local")
  smtp_use_tls    = try(data.infisical_secrets.apps_secrets.secrets["smtp_use_tls"].value, "false")

  # Opcional no Infisical (/apps/web_base_url); sem ele, usa o domínio público do front.
  web_base_url = try(data.infisical_secrets.apps_secrets.secrets["web_base_url"].value, "https://docflow.gabrieldevops.dev.br")

  # Conexões vindas de /databases
  # Usuário e senha codificados: caracteres como @ : / # na senha quebram a URL.
  database_url       = "postgresql+psycopg://${urlencode(data.infisical_secrets.databases_secrets.secrets["postgres_user"].value)}:${urlencode(data.infisical_secrets.databases_secrets.secrets["postgres_password"].value)}@postgres:5432/${data.infisical_secrets.databases_secrets.secrets["postgres_db"].value}"
  redis_url          = "redis://default:${urlencode(data.infisical_secrets.databases_secrets.secrets["redis_password"].value)}@redis:${data.infisical_secrets.databases_secrets.secrets["redis_port"].value}/0"
  s3_internal_url    = "http://silo:9000"
  s3_public_endpoint = data.infisical_secrets.databases_secrets.secrets["silo_public_endpoint"].value
  s3_access_key      = data.infisical_secrets.databases_secrets.secrets["silo_docflow_app_user"].value
  s3_secret_key      = data.infisical_secrets.databases_secrets.secrets["silo_docflow_app_password"].value
}
