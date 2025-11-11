# terraform/secrets.tf
resource "google_secret_manager_secret" "db_password" {
  secret_id = "db_password"
  replication {
    automatic = true
  }
}

resource "google_secret_manager_secret_version" "db_password_v1" {
  secret      = google_secret_manager_secret.db_password.id
  secret_data = var.db_password
}

# These secrets would be populated by a secure CI step,
# not hardcoded. This is an example of *defining* them.
resource "google_secret_manager_secret" "app_private_key" {
  secret_id = "app_private_key"
  replication {
    automatic = true
  }
}

resource "google_secret_manager_secret" "app_public_key" {
  secret_id = "app_public_key"
  replication {
    automatic = true
  }
}
