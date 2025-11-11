# terraform/variables.tf
variable "docker_image_tag" {
  description = "The Docker image tag (git SHA) to deploy."
  type        = string
}

variable "gcp_project_id" {
  description = "The GCP Project ID."
  type        = string
}

variable "gcp_region" {
  description = "The GCP region to deploy resources in."
  type        = string
  default     = "us-central1"
}

variable "db_password" {
  description = "The password for the Cloud SQL database user."
  type        = string
  sensitive   = true
  # In a real environment, this might be a `random_password`
  # or sourced from the CI secret store.
  default = "a_very_strong_password_injected_by_ci"
}
