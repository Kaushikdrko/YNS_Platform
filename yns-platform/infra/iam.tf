# Only `_iam_member` resources: they add one grant and leave the others alone.
# `_binding` and `_policy` can remove existing access.

resource "google_service_account" "worker" {
  account_id   = var.worker_account_id
  display_name = "Scoring worker"

  depends_on = [google_project_service.required]
}

resource "google_service_account" "task_caller" {
  account_id   = var.caller_account_id
  display_name = "Signs in Cloud Tasks requests to the scoring worker"

  depends_on = [google_project_service.required]
}

# No permissions on purpose: the web app reaches data only through the API.
resource "google_service_account" "web" {
  account_id   = var.web_account_id
  display_name = "Web app"

  depends_on = [google_project_service.required]
}

# --- Worker: database, its one secret, Gemini ---

resource "google_project_iam_member" "worker" {
  for_each = toset(["roles/cloudsql.client", "roles/aiplatform.user"])

  project = var.project_id
  role    = each.value
  member  = google_service_account.worker.member
}

resource "google_secret_manager_secret_iam_member" "worker_database_url" {
  project   = var.project_id
  secret_id = var.database_url_secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.worker.member

  depends_on = [google_project_service.required]
}

# --- Worker: add tasks to this queue, signed as the caller account ---

resource "google_cloud_tasks_queue_iam_member" "worker_enqueues" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_tasks_queue.scoring.name
  role     = "roles/cloudtasks.enqueuer"
  member   = google_service_account.worker.member
}

resource "google_service_account_iam_member" "worker_acts_as_caller" {
  service_account_id = google_service_account.task_caller.name
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.worker.member
}

# --- Only the caller account may invoke the worker ---

resource "google_cloud_run_v2_service_iam_member" "caller_invokes_worker" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_run_v2_service.worker.name
  role     = "roles/run.invoker"
  member   = google_service_account.task_caller.member
}

# --- API: add tasks to this queue, signed as the caller account ---

resource "google_cloud_tasks_queue_iam_member" "api_enqueues" {
  project  = var.project_id
  location = var.region
  name     = google_cloud_tasks_queue.scoring.name
  role     = "roles/cloudtasks.enqueuer"
  member   = "serviceAccount:${var.api_service_account_email}"
}

resource "google_service_account_iam_member" "api_acts_as_caller" {
  service_account_id = google_service_account.task_caller.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${var.api_service_account_email}"
}

# --- Cloud Tasks: sign requests to the worker as the caller account ---

# Google's own account for Cloud Tasks, created when its API is enabled.
data "google_project" "current" {
  project_id = var.project_id
}

resource "google_service_account_iam_member" "cloud_tasks_signs_as_caller" {
  service_account_id = google_service_account.task_caller.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:service-${data.google_project.current.number}@gcp-sa-cloudtasks.iam.gserviceaccount.com"

  depends_on = [google_project_service.required]
}

# --- Deployer: may deploy services that run as the new accounts ---

resource "google_service_account_iam_member" "deployer_acts_as" {
  for_each = {
    worker      = google_service_account.worker.name
    task_caller = google_service_account.task_caller.name
    web         = google_service_account.web.name
  }

  service_account_id = each.value
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${var.deployer_service_account_email}"
}
