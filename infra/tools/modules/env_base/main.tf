module "pgadmin" {
  source = "../pgadmin"

  pgadmin_default_email    = var.pgadmin_default_email
  pgadmin_default_password = var.pgadmin_default_password
  pgadmin_port             = var.pgadmin_port
  pgadmin_image_tag        = var.pgadmin_image_tag
}

module "portainer" {
  source = "../portainer"

  portainer_https_port        = var.portainer_https_port
  portainer_db_connection_url = var.portainer_db_connection_url
  portainer_license_key       = var.portainer_license_key
}

module "sonarqube" {
  source = "../sonarqube"

  sonarqube_port       = var.sonarqube_port
  sonarqube_image_name = var.sonarqube_image_name
  sonarqube_image_tag  = var.sonarqube_image_tag
  sonarqube_memory_mb  = var.sonarqube_memory_mb
}

module "mkdocs" {
  source = "../mkdocs"

  image_tag   = var.mkdocs_image_tag
  mkdocs_port = var.mkdocs_port
}
