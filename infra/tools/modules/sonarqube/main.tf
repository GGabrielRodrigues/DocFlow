data "docker_network" "shared" {
  name = "shared-network"
}

# Imagem com o Community Branch Plugin (mc1arke): habilita análise de branches e de
# Pull Requests no SonarQube Community. A versão do plugin acompanha a do SonarQube,
# por isso a tag é fixa — ao atualizar, use a tag do plugin para a nova versão.
resource "docker_image" "sonarqube" {
  name         = "${var.sonarqube_image_name}:${var.sonarqube_image_tag}"
  keep_locally = true
}

resource "docker_volume" "sonarqube_data" {
  name = "sonarqube-data"
}

resource "docker_volume" "sonarqube_extensions" {
  name = "sonarqube-extensions"
}

resource "docker_volume" "sonarqube_logs" {
  name = "sonarqube-logs"
}

resource "docker_container" "sonarqube" {
  name    = "sonarqube"
  image   = docker_image.sonarqube.image_id
  restart = "unless-stopped"
  memory  = var.sonarqube_memory_mb

  # Usa o banco H2 embutido (sem SONAR_JDBC_*) com volumes persistentes,
  # limita o heap das 3 JVMs (ES + Web + CE) para caber no limite de memória do container
  # e desabilita bootstrap checks do Elasticsearch para subir em VMs menores.
  # Não defina SONAR_WEB/CE_JAVAADDITIONALOPTS aqui: a imagem usa essas variáveis
  # para carregar o javaagent do Community Branch Plugin.
  env = [
    "SONAR_ES_BOOTSTRAP_CHECKS_DISABLE=true",
    "SONAR_SEARCH_JAVAOPTS=-Xms256m -Xmx512m",
    "SONAR_WEB_JAVAOPTS=-Xms128m -Xmx512m",
    "SONAR_CE_JAVAOPTS=-Xms128m -Xmx512m"
  ]

  ports {
    internal = 9000
    external = var.sonarqube_port
  }

  volumes {
    volume_name    = docker_volume.sonarqube_data.name
    container_path = "/opt/sonarqube/data"
  }

  volumes {
    volume_name    = docker_volume.sonarqube_extensions.name
    container_path = "/opt/sonarqube/extensions"
  }

  volumes {
    volume_name    = docker_volume.sonarqube_logs.name
    container_path = "/opt/sonarqube/logs"
  }

  networks_advanced {
    name = data.docker_network.shared.name
  }

  lifecycle {
    ignore_changes = [
      network_mode,
      entrypoint
    ]
  }
}
