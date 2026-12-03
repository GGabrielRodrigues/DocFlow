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
