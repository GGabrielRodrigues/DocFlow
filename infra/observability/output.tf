output "grafana_container_name" {
  description = "Name of the Grafana Docker container"
  value       = module.observability_env.grafana_container_name
}

output "grafana_port" {
  description = "External port of the Grafana service"
  value       = module.observability_env.grafana_port
  sensitive   = true
}

output "alloy_container_name" {
  description = "Name of the Grafana Alloy Docker container"
  value       = module.observability_env.alloy_container_name
}

output "prometheus_container_name" {
  description = "Name of the Prometheus Docker container"
  value       = module.observability_env.prometheus_container_name
}

output "prometheus_port" {
  description = "External port of the Prometheus service"
  value       = module.observability_env.prometheus_port
}
