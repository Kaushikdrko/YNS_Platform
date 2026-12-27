locals {
  # Both queues once there are two. With one, the filters stay as they were.
  watched_queues = (
    var.report_queue_name == "" ? "\"${var.queue_name}\"" : "one_of(\"${var.queue_name}\", \"${var.report_queue_name}\")"
  )
}

resource "google_monitoring_notification_channel" "email" {
  count = var.alert_email == "" ? 0 : 1

  display_name = "Scoring alerts"
  type         = "email"
  labels = {
    email_address = var.alert_email
  }

  depends_on = [google_project_service.required]
}

# Counted by Cloud Tasks, not by the worker: a request that Cloud Run's IAM check
# refuses never reaches the worker. A permanent scoring failure returns 200 by
# design, so it is not counted here.
resource "google_monitoring_alert_policy" "worker_failures" {
  display_name          = "${var.worker_service_name}: repeated failures"
  combiner              = "OR"
  notification_channels = google_monitoring_notification_channel.email[*].id

  conditions {
    display_name = "More than 5 failed attempts in 10 minutes"

    condition_threshold {
      filter          = <<-EOT
        resource.type = "cloud_tasks_queue"
        AND resource.labels.queue_id = ${local.watched_queues}
        AND metric.type = "cloudtasks.googleapis.com/queue/task_attempt_count"
        AND metric.labels.response_code != "ok"
      EOT
      comparison      = "COMPARISON_GT"
      threshold_value = 5
      duration        = "0s"

      aggregations {
        alignment_period     = "600s"
        per_series_aligner   = "ALIGN_DELTA"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }

  documentation {
    content   = "Scoring tasks keep failing. Check the worker's logs. If it has none, Cloud Run is refusing the requests: check the grants on the task caller account. See docs/infra.md."
    mime_type = "text/markdown"
  }

  depends_on = [google_project_service.required]
}

# Cloud Tasks has no "age of the oldest task" metric. This watches queue depth:
# it fires when the queue has held at least one task for 15 minutes straight.
resource "google_monitoring_alert_policy" "queue_not_draining" {
  display_name          = "${var.queue_name} queue: tasks waiting for 15 minutes"
  combiner              = "OR"
  notification_channels = google_monitoring_notification_channel.email[*].id

  conditions {
    display_name = "Queue never empty for 15 minutes"

    condition_threshold {
      filter          = <<-EOT
        resource.type = "cloud_tasks_queue"
        AND resource.labels.queue_id = ${local.watched_queues}
        AND metric.type = "cloudtasks.googleapis.com/queue/depth"
      EOT
      comparison      = "COMPARISON_GT"
      threshold_value = 0
      duration        = "900s"

      aggregations {
        alignment_period     = "60s"
        per_series_aligner   = "ALIGN_MAX"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }

  documentation {
    content   = "Scoring tasks are not draining: the queue may be paused, too slow, or failing. See docs/infra.md."
    mime_type = "text/markdown"
  }

  depends_on = [google_project_service.required]
}

# The sweep marks work `failed` after its last requeue and logs `sweep_gave_up`.
# Nothing retries it after that, so one is enough to alert.
resource "google_monitoring_alert_policy" "sweep_gave_up" {
  display_name          = "${var.worker_service_name}: the sweep gave up"
  combiner              = "OR"
  notification_channels = google_monitoring_notification_channel.email[*].id

  conditions {
    display_name = "sweep_gave_up logged"

    condition_matched_log {
      filter = <<-EOT
        resource.type = "cloud_run_revision"
        AND resource.labels.service_name = "${var.worker_service_name}"
        AND jsonPayload.event = "sweep_gave_up"
      EOT
    }
  }

  # Required for log alerts: at most one notification in this period.
  alert_strategy {
    notification_rate_limit {
      period = "3600s"
    }
  }

  documentation {
    content   = "The sweep stopped retrying an answer, revision or report and marked it failed. Search the worker's logs for sweep_gave_up. See docs/infra.md."
    mime_type = "text/markdown"
  }

  depends_on = [google_project_service.required]
}
