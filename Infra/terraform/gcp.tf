locals {
  default_scopes = [
    "https://www.googleapis.com/auth/devstorage.read_only",
    "https://www.googleapis.com/auth/logging.write",
    "https://www.googleapis.com/auth/monitoring.write",
    "https://www.googleapis.com/auth/service.management.readonly",
    "https://www.googleapis.com/auth/servicecontrol",
    "https://www.googleapis.com/auth/trace.append",
  ]

  service_account_email = "587756145573-compute@developer.gserviceaccount.com"
  image                 = "debian-cloud/debian-12-bookworm-v20260417"
}

# ── Monitoring VM ─────────────────────────────────────────────────────────────
resource "google_compute_instance" "monitoring" {
  name                       = "monitoring"
  zone                       = var.gcp_zone
  machine_type               = "e2-medium"
  key_revocation_action_type = "NONE"

  tags = ["http-server", "https-server"]

  boot_disk {
    auto_delete = true
    device_name = "monitoring"
    mode        = "READ_WRITE"

    initialize_params {
      image = local.image
      size  = 10
      type  = "pd-balanced"
    }
  }

  network_interface {
    network    = "default"
    subnetwork = "default"

    access_config {
      network_tier = "STANDARD"
    }
  }

  scheduling {
    automatic_restart   = true
    on_host_maintenance = "MIGRATE"
    preemptible         = false
    provisioning_model  = "STANDARD"
  }

  service_account {
    email  = local.service_account_email
    scopes = ["https://www.googleapis.com/auth/cloud-platform"]
  }

  shielded_instance_config {
    enable_integrity_monitoring = true
    enable_secure_boot          = false
    enable_vtpm                 = true
  }

  reservation_affinity {
    type = "ANY_RESERVATION"
  }

  metadata = {
    enable-osconfig = "TRUE"
    ssh-keys        = "ejjem:ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAescCMi+Edi/ozDTxC+WK2H0yGPKQZTW/3tJckWIzke ejjem"
  }
}

# ── CICD VM (Jenkins) ─────────────────────────────────────────────────────────
resource "google_compute_instance" "cicd" {
  name                       = "cicd"
  zone                       = var.gcp_zone
  machine_type               = "e2-medium"
  key_revocation_action_type = "NONE"

  tags = ["http-server", "https-server", "jenkins"]

  boot_disk {
    auto_delete = true
    device_name = "cicd"
    mode        = "READ_WRITE"

    initialize_params {
      image = local.image
      size  = 10
      type  = "pd-balanced"
    }
  }

  network_interface {
    network    = "default"
    subnetwork = "default"

    access_config {
      network_tier = "PREMIUM"
    }
  }

  scheduling {
    automatic_restart   = true
    on_host_maintenance = "MIGRATE"
    preemptible         = false
    provisioning_model  = "STANDARD"
  }

  service_account {
    email  = local.service_account_email
    scopes = local.default_scopes
  }

  shielded_instance_config {
    enable_integrity_monitoring = true
    enable_secure_boot          = false
    enable_vtpm                 = true
  }

  reservation_affinity {
    type = "ANY_RESERVATION"
  }

  metadata = {
    enable-osconfig = "TRUE"
    ssh-keys        = "ejjem:ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAescCMi+Edi/ozDTxC+WK2H0yGPKQZTW/3tJckWIzke ejjem"
  }
}

# ── Kafka VM ──────────────────────────────────────────────────────────────────
resource "google_compute_instance" "kafka" {
  name                       = "kafka"
  zone                       = var.gcp_zone
  machine_type               = "e2-medium"
  key_revocation_action_type = "NONE"

  tags = ["http-server", "https-server", "kafka"]

  boot_disk {
    auto_delete = true
    device_name = "kafka"
    mode        = "READ_WRITE"

    initialize_params {
      image = local.image
      size  = 15
      type  = "pd-balanced"
    }
  }

  network_interface {
    network    = "default"
    subnetwork = "default"

    access_config {
      network_tier = "PREMIUM"
    }
  }

  scheduling {
    automatic_restart   = true
    on_host_maintenance = "MIGRATE"
    preemptible         = false
    provisioning_model  = "STANDARD"
  }

  service_account {
    email  = local.service_account_email
    scopes = local.default_scopes
  }

  shielded_instance_config {
    enable_integrity_monitoring = true
    enable_secure_boot          = false
    enable_vtpm                 = true
  }

  reservation_affinity {
    type = "ANY_RESERVATION"
  }

  metadata = {
    enable-osconfig = "TRUE"
    ssh-keys        = "ejjem:ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAescCMi+Edi/ozDTxC+WK2H0yGPKQZTW/3tJckWIzke ejjem"
  }
}
