variable "sonarqube_port" {
  type        = number
  description = "External port mapped to SonarQube Web UI"
  default     = 9002
}

variable "sonarqube_image_tag" {
  type        = string
  description = "Tag of the sonarqube Docker image to use"
  default     = "community"
}

variable "sonarqube_memory_mb" {
  type        = number
  description = "Memory limit (MB) for the SonarQube container"
  default     = 2560
}
