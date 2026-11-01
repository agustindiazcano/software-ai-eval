variable "project_id" {
  type = string
}

variable "region" {
  type = string
}

variable "github_repository_id" {
  type        = string
  description = "Numeric id of the GitHub repository"
}

variable "github_owner_id" {
  type        = string
  description = "Numeric id of the GitHub account that owns the repository"
}

resource "google_service_account" "github_deployer" {
  account_id = "github-deployer"
}

resource "google_service_account" "frontend_runtime" {
  account_id = "frontend-runtime"
}

resource "google_service_account" "api_runtime" {
  account_id = "api-runtime"
}

resource "google_service_account" "admin_runtime" {
  account_id = "admin-runtime"
}

resource "google_service_account" "consumer_runtime" {
  account_id = "consumer-runtime"
}

resource "google_service_account" "reaper_runtime" {
  account_id = "reaper-runtime"
}

resource "google_service_account" "migrate_runtime" {
  account_id = "migrate-runtime"
}

resource "google_artifact_registry_repository" "images" {
  repository_id = "images"
  location      = var.region
  format        = "DOCKER"
}

resource "google_cloud_run_v2_service" "frontend" {
  name     = "frontend"
  location = var.region
  template {
    service_account = google_service_account.frontend_runtime.email
  }
}

resource "google_cloud_run_v2_service" "api" {
  name     = "api"
  location = var.region
  template {
    service_account = google_service_account.api_runtime.email
  }
}

resource "google_cloud_run_v2_service" "admin" {
  name     = "admin"
  location = var.region
  template {
    service_account = google_service_account.admin_runtime.email
  }
}

resource "google_cloud_run_v2_worker_pool" "consumer" {
  name     = "consumer"
  location = var.region
  template {
    service_account = google_service_account.consumer_runtime.email
  }
}

resource "google_cloud_run_v2_worker_pool" "reaper" {
  name     = "reaper"
  location = var.region
  template {
    service_account = google_service_account.reaper_runtime.email
  }
}

resource "google_cloud_run_v2_job" "schema_migrate" {
  name     = "schema-migrate"
  location = var.region
  template {
    template {
      service_account = google_service_account.migrate_runtime.email
    }
  }
}

resource "google_iam_workload_identity_pool" "ci" {
  workload_identity_pool_id = "ci"
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.ci.workload_identity_pool_id
  workload_identity_pool_provider_id = "github-oidc"
  attribute_mapping = {
    "google.subject"                = "assertion.sub"
    "attribute.repository_id"       = "assertion.repository_id"
    "attribute.repository_owner_id" = "assertion.repository_owner_id"
    "attribute.ref"                 = "assertion.ref"
  }
  attribute_condition = "assertion.repository_id == '${var.github_repository_id}' && assertion.repository_owner_id == '${var.github_owner_id}'"
  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account_iam_member" "github_main_impersonates" {
  service_account_id = google_service_account.github_deployer.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.ci.name}/attribute.ref/refs/heads/main"
}

resource "google_project_iam_custom_role" "operations_reader" {
  role_id     = "runOperationsReader"
  title       = "Cloud Run operations reader"
  permissions = ["run.operations.get"]
}

resource "google_project_iam_member" "deployer_operations" {
  project = var.project_id
  role    = google_project_iam_custom_role.operations_reader.id
  member  = google_service_account.github_deployer.member
}

resource "google_artifact_registry_repository_iam_member" "push_images" {
  repository = google_artifact_registry_repository.images.name
  location   = var.region
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.github_deployer.member
}

resource "google_cloud_run_v2_service_iam_member" "deploy_frontend" {
  name     = google_cloud_run_v2_service.frontend.name
  location = var.region
  role     = "roles/run.developer"
  member   = google_service_account.github_deployer.member
}

resource "google_cloud_run_v2_service_iam_member" "deploy_api" {
  name     = google_cloud_run_v2_service.api.name
  location = var.region
  role     = "roles/run.developer"
  member   = google_service_account.github_deployer.member
}

resource "google_cloud_run_v2_service_iam_member" "deploy_admin" {
  name     = google_cloud_run_v2_service.admin.name
  location = var.region
  role     = "roles/run.developer"
  member   = google_service_account.github_deployer.member
}

resource "google_cloud_run_v2_worker_pool_iam_member" "deploy_consumer" {
  name     = google_cloud_run_v2_worker_pool.consumer.name
  location = var.region
  role     = "roles/run.developer"
  member   = google_service_account.github_deployer.member
}

resource "google_cloud_run_v2_worker_pool_iam_member" "deploy_reaper" {
  name     = google_cloud_run_v2_worker_pool.reaper.name
  location = var.region
  role     = "roles/run.developer"
  member   = google_service_account.github_deployer.member
}

resource "google_service_account_iam_member" "act_as_frontend_runtime" {
  service_account_id = google_service_account.frontend_runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.github_deployer.member
}

resource "google_service_account_iam_member" "act_as_api_runtime" {
  service_account_id = google_service_account.api_runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.github_deployer.member
}

resource "google_service_account_iam_member" "act_as_admin_runtime" {
  service_account_id = google_service_account.admin_runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.github_deployer.member
}

resource "google_service_account_iam_member" "act_as_consumer_runtime" {
  service_account_id = google_service_account.consumer_runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.github_deployer.member
}

resource "google_service_account_iam_member" "act_as_reaper_runtime" {
  service_account_id = google_service_account.reaper_runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.github_deployer.member
}

resource "google_service_account_iam_member" "act_as_migrate_runtime" {
  service_account_id = google_service_account.migrate_runtime.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.github_deployer.member
}
