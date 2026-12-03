data "docker_network" "shared" {
  name = "shared-network"
}

# Imagem gerada pelo workflow deploy-docs.yml a partir de infra/tools/mkdocs/Dockerfile.
resource "docker_image" "mkdocs" {
  name          = "${var.image_registry}/${var.image_name}:${var.image_tag}"
  keep_locally  = true
  pull_triggers = [var.image_tag]
}

resource "docker_container" "mkdocs" {
  name    = "docflow-docs"
  image   = docker_image.mkdocs.image_id
  restart = "unless-stopped"
  memory  = var.mkdocs_memory_mb

  # Site estático em Nginx sem root (porta interna 8080). Acesso privado via Tailscale.
  ports {
    internal = 8080
    external = var.mkdocs_port
  }

  networks_advanced {
    name    = data.docker_network.shared.name
    aliases = ["docflow-docs"]
  }

  lifecycle {
    ignore_changes = [
      network_mode,
      entrypoint,
      volumes,
      env
    ]
  }
}
