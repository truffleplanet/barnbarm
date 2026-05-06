# ── Monitoring VM ─────────────────────────────────────────────────────────────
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

# ── CICD VM (Jenkins) ─────────────────────────────────────────────────────────
output "cicd_name" {
  value = google_compute_instance.cicd.name
}

output "cicd_instance_id" {
  value = google_compute_instance.cicd.instance_id
}

output "cicd_internal_ip" {
  value = google_compute_instance.cicd.network_interface[0].network_ip
}

output "cicd_external_ip" {
  value = google_compute_instance.cicd.network_interface[0].access_config[0].nat_ip
}

# ── Kafka VM ──────────────────────────────────────────────────────────────────
output "kafka_name" {
  value = google_compute_instance.kafka.name
}

output "kafka_instance_id" {
  value = google_compute_instance.kafka.instance_id
}

output "kafka_internal_ip" {
  value = google_compute_instance.kafka.network_interface[0].network_ip
}

output "kafka_external_ip" {
  value = google_compute_instance.kafka.network_interface[0].access_config[0].nat_ip
}
