# The sweep finds work whose task was lost and queues it again (app/worker.py).
#
# It signs in as the queue's caller account. That account's only grant is to invoke
# the worker, and Cloud Run can't limit a grant to one path, so a second account
# could call exactly the same things.
#
# Created paused, because it can start AI calls. After that it is paused and resumed by
# hand, and an apply leaves it as it is. See docs/infra.md.
resource "google_cloud_scheduler_job" "sweep" {
  name      = var.sweep_job_name
  region    = var.region
  schedule  = "*/2 * * * *"
  time_zone = "Etc/UTC"
  paused    = true

  # How long Scheduler waits for the reply. No retries: the next run is soon.
  attempt_deadline = "${var.worker_timeout_seconds}s"

  retry_config {
    retry_count = 0
  }

  http_target {
    http_method = "POST"
    uri         = "${google_cloud_run_v2_service.worker.uri}/tasks/sweep"

    oidc_token {
      service_account_email = google_service_account.task_caller.email
      audience              = google_cloud_run_v2_service.worker.uri
    }
  }

  lifecycle {
    # Google doesn't report a retry count of 0 back, so every plan would show it as a change.
    ignore_changes = [paused, retry_config]
  }

  depends_on = [
    google_project_service.required,
    google_project_iam_member.caller_invokes_worker,
  ]
}
