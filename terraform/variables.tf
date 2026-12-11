variable "project_name" {
  description = "Project identifier."
  type        = string
  default     = "webguard"
}

# --- Target Ubuntu Server (WSL2 / VirtualBox / VMware / Multipass / Remote Ubuntu) ---
variable "ubuntu_host_ip" {
  description = "IP address or hostname of the target Ubuntu server."
  type        = string
  default     = "127.0.0.1"
}

variable "ssh_user" {
  description = "SSH username on the Ubuntu server (used when use_local_connection = false)."
  type        = string
  default     = "ubuntu"
}

variable "ssh_private_key_path" {
  description = "Path to SSH private key for Ansible (leave empty for local connection)."
  type        = string
  default     = ""
}

variable "use_local_connection" {
  description = "Set true when running Ansible directly inside the target Ubuntu host or WSL2."
  type        = bool
  default     = true
}

# --- Application & Monitoring Configuration (non-secret) ---
variable "app_dir" {
  description = "Installation directory on the Ubuntu server."
  type        = string
  default     = "/opt/webguard"
}

variable "web_port" {
  description = "Dedicated Apache HTTP port for WEBGUARD dashboard and Nagios UI."
  type        = string
  default     = "8090"
}

variable "db_name" {
  description = "MySQL database name."
  type        = string
  default     = "webguard"
}

variable "db_user" {
  description = "MySQL application username."
  type        = string
  default     = "webguard_user"
}

variable "nagios_admin_user" {
  description = "Nagios Core web interface username."
  type        = string
  default     = "nagiosadmin"
}

variable "nagios_core_version" {
  description = "Nagios Core 4.x version to compile and install."
  type        = string
  default     = "4.5.3"
}

variable "nagios_plugins_version" {
  description = "Nagios official plugins version to compile and install."
  type        = string
  default     = "2.4.0"
}
