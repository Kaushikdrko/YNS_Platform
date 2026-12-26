locals {
  # What the scoring queue gives up while reports have a queue of their own.
  reports_per_second = var.report_queue_in_use ? var.report_queue_max_dispatches_per_second : 0
  reports_at_once    = var.report_queue_in_use ? var.report_queue_max_concurrent_dispatches : 0

  # Settings the worker gets only when they are used, so the defaults add nothing to it.
  optional_worker_env = merge(
    var.worker_db_pool_size == null ? {} : { DB_POOL_SIZE = tostring(var.worker_db_pool_size) },
    var.worker_db_max_overflow == null ? {} : { DB_MAX_OVERFLOW = tostring(var.worker_db_max_overflow) },
    var.fake_gemini ? { FAKE_GEMINI = "true" } : {},
    var.worker_exit_after_claim ? { WORKER_EXIT_AFTER_CLAIM = "true" } : {},
    var.worker_tracing == "off" ? {} : { TRACING = var.worker_tracing },
    var.report_queue_in_use ? { REPORT_QUEUE = one(google_cloud_tasks_queue.reports[*].id) } : {},
  )
}

resource "google_cloud_tasks_queue" "scoring" {
  name     = var.queue_name
  location = var.region

  # Chosen from the load test. See docs/infra.md.
  rate_limits {
    max_dispatches_per_second = var.queue_max_dispatches_per_second - local.reports_per_second
    max_concurrent_dispatches = var.queue_max_concurrent_dispatches - local.reports_at_once
  }

  retry_config {
    max_attempts  = var.queue_max_attempts
    min_backoff   = "${var.queue_min_backoff_seconds}s"
    max_backoff   = "${var.queue_max_backoff_seconds}s"
    max_doublings = var.queue_max_doublings
  }

  lifecycle {
    precondition {
      condition     = var.queue_max_concurrent_dispatches <= var.worker_max_instances * var.worker_concurrency
      error_message = "The queue would send more requests at once than the worker can take."
    }
  }

  depends_on = [google_project_service.required]
}

# Optional. Delivers to the same worker, with the same retries.
resource "google_cloud_tasks_queue" "reports" {
  count = var.report_queue_name == "" ? 0 : 1

  name     = var.report_queue_name
  location = var.region

  rate_limits {
    max_dispatches_per_second = var.report_queue_max_dispatches_per_second
    max_concurrent_dispatches = var.report_queue_max_concurrent_dispatches
  }

  retry_config {
    max_attempts  = var.queue_max_attempts
    min_backoff   = "${var.queue_min_backoff_seconds}s"
    max_backoff   = "${var.queue_max_backoff_seconds}s"
    max_doublings = var.queue_max_doublings
  }

  depends_on = [google_project_service.required]
}

resource "google_cloud_run_v2_service" "worker" {
  name     = var.worker_service_name
  location = var.region

  # Cloud Run's IAM check is what keeps the public out: there is no allUsers
  # grant, and the check must stay on.
  ingress              = "INGRESS_TRAFFIC_ALL"
  invoker_iam_disabled = false

  template {
    service_account                  = google_service_account.worker.email
    timeout                          = "${var.worker_timeout_seconds}s"
    max_instance_request_concurrency = var.worker_concurrency

    scaling {
      min_instance_count = var.worker_min_instances
      max_instance_count = var.worker_max_instances
    }

    containers {
      image = var.worker_image

      # The API's image, started as the worker.
      command = ["sh", "-c"]
      args    = ["uvicorn app.worker:app --host 0.0.0.0 --port $${PORT:-8080}"]

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
      }

      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "GCP_LOCATION"
        value = var.gcp_location
      }
      env {
        name  = "GEMINI_MODEL"
        value = var.gemini_model
      }
      # One Gemini call for each request the instance takes at once.
      env {
        name  = "GEMINI_MAX_CONCURRENT"
        value = tostring(var.worker_concurrency)
      }
      # The worker queues tasks too: a report after the last score, and lost
      # work found by the sweep. A service can't refer to its own `uri`, so this
      # is Cloud Run's other URL for it, which is known in advance.
      env {
        name  = "SCORING_MODE"
        value = "queue"
      }
      env {
        name  = "SCORING_QUEUE"
        value = google_cloud_tasks_queue.scoring.id
      }
      env {
        name  = "SCORING_WORKER_URL"
        value = "https://${var.worker_service_name}-${data.google_project.current.number}.${var.region}.run.app"
      }
      env {
        name  = "SCORING_CALLER_ACCOUNT"
        value = google_service_account.task_caller.email
      }
      env {
        name = "DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = var.database_url_secret_id
            version = "latest"
          }
        }
      }
      dynamic "env" {
        for_each = local.optional_worker_env
        content {
          name  = env.key
          value = env.value
        }
      }

      volume_mounts {
        name       = "cloudsql"
        mount_path = "/cloudsql"
      }
    }

    volumes {
      name = "cloudsql"
      cloud_sql_instance {
        instances = ["${var.project_id}:${var.region}:${var.cloud_sql_instance_name}"]
      }
    }
  }

  lifecycle {
    precondition {
      condition     = var.worker_min_instances >= 0 && var.worker_min_instances <= var.worker_max_instances
      error_message = "worker_min_instances must be between 0 and worker_max_instances."
    }

    # The deploy workflow owns the image. `client*` are labels gcloud adds.
    ignore_changes = [
      template[0].containers[0].image,
      client,
      client_version,
    ]
  }

  # The first revision can't start without these.
  depends_on = [
    google_project_service.required,
    google_project_iam_member.worker,
    google_project_iam_member.worker_database_url,
  ]
}
