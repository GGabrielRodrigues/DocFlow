variable "prometheus_port" {
  type        = number
  description = "External port mapped to Prometheus HTTP UI/API"
  default     = 9091
}

variable "prometheus_image_tag" {
  type        = string
  description = "The tag of the prom/prometheus Docker image to use"
  default     = "v2.55.1"
}

variable "prometheus_retention_time" {
  type        = string
  description = "Time series retention duration in Prometheus (e.g., 15d)"
  default     = "15d"
}

variable "scrape_interval" {
  type        = string
  description = "Global scrape interval for Prometheus targets"
  default     = "15s"
}

variable "api_target" {
  type        = string
  description = "Internal host:port target of the DocFlow API exposing /metrics"
  default     = "docflow-api:8000"
}
