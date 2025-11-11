# terraform/service.tf
resource "google_project_service" "apis" {
  for_each = toset([
    "run.googleapis.com",
    "sqladmin.googleapis.com",
    "secretmanager.googleapis.com",
    "compute.googleapis.com",
    "servicenetworking.googleapis.com"
  ])
  service            = each.key
  disable_on_destroy = false
}

resource "google_service_account" "cloud_run" {
  account_id   = "wastenot-api-sa"
  display_name = "WasteNot API Service Account"
}

# Grant SA access to Secret Manager
resource "google_project_iam_member" "secret_accessor" {
  project = var.gcp_project_id
  role    = "roles/secretmanager.secretAccessor"
  member  = google_service_account.cloud_run.member
}

# Grant SA access to Cloud SQL
resource "google_project_iam_member" "sql_client" {
  project = var.gcp_project_id
  role    = "roles/cloudsql.client"
  member  = google_service_account.cloud_run.member
}

resource "google_cloud_run_v2_service" "main" {
  name     = "wastenot-api"
  location = var.gcp_region
  
  # Allow unauthenticated access (for this example)
  # In production, you'd put this behind a load balancer
  # with IAP (Identity-Aware Proxy) or API Gateway.
  ingress = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.cloud_run.email
    containers {
      image = "ghcr.io/${var.github_repository}:${var.docker_image_tag}"
      ports {
        container_port = 8000
      }

      env {
        name  = "ASYNC_DATABASE_URL"
        value = "postgresql+asyncpg://${google_sql_user.main_user.name}:${var.db_password}@/${google_sql_database.main_db.name}?host=/cloudsql/${google_sql_database_instance.main.connection_name}"
      }

      env {
        name  = "DATABASE_URL" # For Alembic
        value = "postgresql+psycopg2://${google_sql_user.main_user.name}:${var.db_password}@/${google_sql_database.main_db.name}?host=/cloudsql/${google_sql_database_instance.main.connection_name}"
      }
      
      env {
        name = "OTEL_EXPORTER_OTLP_ENDPOINT"
        value = "" # In GCP, you'd use Cloud Trace/Monitoring
      }

      # Mount secrets as files, just like in docker-compose
      volume_mounts {
        name = "private-key-volume"
        mount_path = "/run/secrets/APP_PRIVATE_KEY"
        read_only = true
      }
      volume_mounts {
        name = "public-key-volume"
        mount_path = "/run/secrets/APP_PUBLIC_KEY"
        read_only = true
      }
    }

    volumes {
      name = "private-key-volume"
      secret {
        secret = google_secret_manager_secret.app_private_key.secret_id
        items {
          version = "latest"
          path    = "APP_PRIVATE_KEY" # Filename inside the volume
        }
      }
    }
    volumes {
      name = "public-key-volume"
      secret {
        secret = google_secret_manager_secret.app_public_key.secret_id
        items {
          version = "latest"
          path    = "APP_PUBLIC_KEY"
        }
      }
    }

    # VPC Connector for Cloud SQL
    vpc_access {
      connector = google_vpc_access_connector.main.id
      egress    = "ALL_TRAFFIC"
    }
  }

  depends_on = [
    google_project_service.apis,
    google_service_networking_connection.private_service_access
  ]
}

resource "google_vpc_access_connector" "main" {
  name    = "wastenot-vpc-connector"
  region  = var.gcp_region
  network = google_compute_network.default.id
  ip_cidr_range = "10.8.0.0/28"
}
