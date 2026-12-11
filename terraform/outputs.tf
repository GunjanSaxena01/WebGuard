output "server_ip" {
  description = "Target Ubuntu server IP address."
  value       = local.target_ip
}

output "ansible_inventory_file" {
  description = "Path to the Terraform-generated Ansible inventory."
  value       = local_file.ansible_inventory.filename
}

output "dashboard_url" {
  description = "WEBGUARD React Dashboard URL served by Apache."
  value       = "http://${local.target_ip}:${var.web_port}/"
}

output "nagios_url" {
  description = "Nagios Core 4.x Web UI URL."
  value       = "http://${local.target_ip}:${var.web_port}/nagios"
}

output "flask_health_url" {
  description = "Flask backend health check URL."
  value       = "http://${local.target_ip}:5000/health"
}
