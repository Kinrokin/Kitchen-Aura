# terraform/main.tf
terraform {
  required_version = ">= 1.0"
  
  # State is stored remotely in a GCS bucket
  # The bucket name is passed in via the CI pipeline
  backend "gcs" {}

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
  }
}

provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
}
