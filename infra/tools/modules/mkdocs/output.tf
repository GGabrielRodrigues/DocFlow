output "container_name" {
  description = "Nome do contêiner do hub de documentação"
  value       = docker_container.mkdocs.name
}

output "mkdocs_port" {
  description = "Porta externa do hub de documentação"
  value       = var.mkdocs_port
}
