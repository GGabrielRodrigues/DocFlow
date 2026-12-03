variable "image_registry" {
  type        = string
  description = "Registry da imagem Docker do hub de documentação"
  default     = "ghcr.io"
}

variable "image_name" {
  type        = string
  description = "Nome da imagem Docker do hub de documentação (infra/tools/mkdocs/Dockerfile)"
  default     = "ggabrielrodrigues/docflow-docs"
}

variable "image_tag" {
  type        = string
  description = "Tag da imagem Docker do hub de documentação"
  default     = "latest"
}

variable "mkdocs_port" {
  type        = number
  description = "Porta externa mapeada para o hub de documentação (MkDocs)"
  default     = 8090
}

variable "mkdocs_memory_mb" {
  type        = number
  description = "Limite de memória (MB) do contêiner do hub de documentação"
  default     = 128
}
