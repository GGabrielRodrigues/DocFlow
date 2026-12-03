data "docker_network" "shared" {
  name = "shared-network"
}

resource "docker_image" "prometheus" {
  name         = "prom/prometheus:${var.prometheus_image_tag}"
  keep_locally = true
}

resource "docker_volume" "prometheus_data" {
  name = "prometheus-data"
}

resource "docker_container" "prometheus" {
  name    = "prometheus"
  image   = docker_image.prometheus.image_id
  restart = "always"

  ports {
    internal = 9090
    external = var.prometheus_port
  }

  volumes {
    volume_name    = docker_volume.prometheus_data.name
    container_path = "/prometheus"
  }

  upload {
    content = templatefile("${path.module}/files/prometheus.yml", {
      scrape_interval = var.scrape_interval
      api_target      = var.api_target
    })
    file = "/etc/prometheus/prometheus.yml"
  }

  command = [
    "--config.file=/etc/prometheus/prometheus.yml",
    "--storage.tsdb.path=/prometheus",
    "--storage.tsdb.retention.time=${var.prometheus_retention_time}",
    "--web.enable-lifecycle"
  ]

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
