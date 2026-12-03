output "pgadmin_container_name" {
  description = "Nome do contêiner do pgAdmin"
  value       = module.tools_env.pgadmin_container_name
}

output "portainer_container_name" {
  description = "Nome do contêiner do Portainer"
  value       = module.tools_env.portainer_container_name
}

output "sonarqube_container_name" {
  description = "Nome do contêiner do SonarQube"
  value       = module.tools_env.sonarqube_container_name
}

output "sonarqube_port" {
  description = "Porta externa do SonarQube"
  value       = module.tools_env.sonarqube_port
}

output "mkdocs_container_name" {
  description = "Nome do contêiner do hub de documentação"
  value       = module.tools_env.mkdocs_container_name
}

output "mkdocs_port" {
  description = "Porta externa do hub de documentação"
  value       = module.tools_env.mkdocs_port
}
