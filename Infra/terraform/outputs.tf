output "monitoring_name" {
  value = google_compute_instance.monitoring.name
}

output "monitoring_instance_id" {
  value = google_compute_instance.monitoring.instance_id
}

output "monitoring_self_link" {
  value = google_compute_instance.monitoring.self_link
}

output "monitoring_internal_ip" {
  value = google_compute_instance.monitoring.network_interface[0].network_ip
}

output "monitoring_external_ip" {
  value = google_compute_instance.monitoring.network_interface[0].access_config[0].nat_ip
}