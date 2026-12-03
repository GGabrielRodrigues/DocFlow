output "container_name" {
  description = "Nome do contêiner do SonarQube"
  value       = docker_container.sonarqube.name
}

output "sonarqube_port" {
  description = "Porta externa do SonarQube"
  value       = var.sonarqube_port
}
