# terraform/database.tf
resource "google_sql_database_instance" "main" {
  name             = "wastenot-db-instance"
  database_version = "POSTGRES_15"
  region           = var.gcp_region
  
  settings {
    tier = "db-f1-micro" # Smallest tier for this example
    ip_configuration {
      ipv4_enabled    = true
      private_network = google_compute_network.default.id
    }
  }

  deletion_protection = false # Set to true for real production
}

# Default VPC network
resource "google_compute_network" "default" {
  name                    = "default-vpc"
  auto_create_subnetworks = true
}

# VPC peering for serverless
resource "google_compute_global_address" "private_ip_address" {
  name          = "private-ip-address"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 16
  network       = google_compute_network.default.id
}

resource "google_service_networking_connection" "private_service_access" {
  network                 = google_compute_network.default.id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.private_ip_address.name]
}

resource "google_sql_database" "main_db" {
  name     = "wastenot"
  instance = google_sql_database_instance.main.name
}

resource "google_sql_user" "main_user" {
  name     = "wastenot_user"
  instance = google_sql_database_instance.main.name
  password = var.db_password
}
