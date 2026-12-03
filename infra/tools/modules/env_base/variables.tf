variable "pgadmin_default_email" {
  type        = string
  description = "Default email for pgAdmin initial administrator account"
  sensitive   = true
}

variable "pgadmin_default_password" {
  type        = string
  description = "Default password for pgAdmin initial administrator account"
  sensitive   = true
}

variable "pgadmin_port" {
  type        = number
  description = "External port mapped to pgAdmin"
  default     = 5050
}

variable "pgadmin_image_tag" {
  type        = string
  description = "The tag of the dpage/pgadmin4 image to use"
  default     = "latest"
}

variable "portainer_https_port" {
  type        = number
  description = "External port for Portainer UI"
  default     = 9443
}

variable "portainer_db_connection_url" {
  type        = string
  description = "Database connection URL for Portainer"
  sensitive   = true
  default     = ""
}

variable "portainer_license_key" {
  type        = string
  description = "Portainer Business Edition license key"
  sensitive   = true
  default     = ""
}

variable "sonarqube_port" {
  type        = number
  description = "External port mapped to SonarQube Web UI"
  default     = 9002
}

variable "sonarqube_image_name" {
  type        = string
  description = "SonarQube Docker image (Community + Community Branch Plugin for branch/PR analysis)"
  default     = "mc1arke/sonarqube-with-community-branch-plugin"
}

variable "sonarqube_image_tag" {
  type        = string
  description = "Tag of the SonarQube image; pinned because the plugin version must match the SonarQube version"
  default     = "26.11.0.134175-community"
}

variable "sonarqube_memory_mb" {
  type        = number
  description = "Memory limit (MB) for the SonarQube container"
  default     = 2560
}

variable "mkdocs_image_tag" {
  type        = string
  description = "Tag da imagem Docker do hub de documentação (MkDocs)"
  default     = "latest"
}

variable "mkdocs_port" {
  type        = number
  description = "Porta externa mapeada para o hub de documentação (MkDocs)"
  default     = 8090
}
