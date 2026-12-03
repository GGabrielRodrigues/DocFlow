output "prometheus_container_name" {
  value       = docker_container.prometheus.name
  description = "Name of the Prometheus Docker container"
}

output "prometheus_port" {
  value       = var.prometheus_port
  description = "External port of the Prometheus service"
}
