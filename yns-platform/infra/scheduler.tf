# The sweep finds work whose task was lost and queues it again (app/worker.py).
#
# It signs in as the queue's caller account. That account's only grant is to invoke
# the worker, and Cloud Run can't limit a grant to one path, so a second account
# could call exactly the same things.
#
# `paused` is deliberately not set: then a job paused by hand stays paused on the
# next apply. See docs/infra.md.
resource "google_cloud_scheduler_job" "sweep" {
  name      = var.sweep_job_name
  region    = var.region
  schedule  = "*/2 * * * *"
  time_zone = "Etc/UTC"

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

  depends_on = [
    google_project_service.required,
    google_cloud_run_v2_service_iam_member.caller_invokes_worker,
  ]
}
