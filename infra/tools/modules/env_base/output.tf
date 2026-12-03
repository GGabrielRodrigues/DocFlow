output "pgadmin_container_name" {
  description = "Nome do contêiner do pgAdmin"
  value       = module.pgadmin.container_name
}

output "portainer_container_name" {
  description = "Nome do contêiner do Portainer"
  value       = module.portainer.container_name
}

output "sonarqube_container_name" {
  description = "Nome do contêiner do SonarQube"
  value       = module.sonarqube.container_name
}

output "sonarqube_port" {
  description = "Porta externa do SonarQube"
  value       = module.sonarqube.sonarqube_port
}

output "mkdocs_container_name" {
  description = "Nome do contêiner do hub de documentação"
  value       = module.mkdocs.container_name
}

output "mkdocs_port" {
  description = "Porta externa do hub de documentação"
  value       = module.mkdocs.mkdocs_port
}
