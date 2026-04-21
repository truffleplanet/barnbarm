resource "google_compute_instance" "monitoring" {
  name                     = "monitoring"
  zone                     = var.gcp_zone
  machine_type             = "e2-medium"
  key_revocation_action_type = "NONE"

  tags = [
    "http-server",
    "https-server"
  ]

  boot_disk {
    auto_delete = true
    device_name = "monitoring"
    mode        = "READ_WRITE"

    initialize_params {
      image = "debian-cloud/debian-12-bookworm-v20260417"
      size  = 10
      type  = "pd-balanced"
    }
  }

  network_interface {
    network    = "default"
    subnetwork = "default"

    access_config {}
  }

  scheduling {
    automatic_restart   = true
    on_host_maintenance = "MIGRATE"
    preemptible         = false
    provisioning_model  = "STANDARD"
  }

  service_account {
    email  = "587756145573-compute@developer.gserviceaccount.com"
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
    ssh-keys        = <<-EOT
      ejjem:ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAescCMi+Edi/ozDTxC+WK2H0yGPKQZTW/3tJckWIzke ejjem
      ssafy_jemin627:ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBOHSYdlg+K+DgEqeeEZwzFn/XsJLD6Mu9FOjYY7jM1boSTgvBSd8Wr/NyoslVF2zEIcs+JHWIEUFeKSASBP0HcA= google-ssh
      ssafy_jemin627:ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQCDEkKCB1mxgpsdYKlrLBrZFP45ZmWh2HA8Vpf/JIHdYPrarQeN3h0PgMQ+da4AQGOrHUf7GLbUJwUbTOy6mfAale+adoXLSxwCVoUA7DeAZm27AX6lGnJdWLGLNkbnyyEdVscNQK6+jGvS0VO7NLRBuyIP8jvZUmP/H/zEzwV5Q15kHR5OssxGgFtAgUP/oX2eInVkWiFCe4RJ1761D8vli15ild/jHvkK6Wzii7fhShnO4oKTiSIfzVGEjNjOBOKkRC5yhPwnMBjr22sptk86Z0SIKYY+FLtYsNjxtJxy2H4w5AjkdXZOLjr3gihYDRNWnrVY14GXGBqwIiTbmQwv google-ssh
    EOT
  }
}