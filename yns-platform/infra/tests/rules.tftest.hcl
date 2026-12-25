# The provider is mocked: nothing here talks to Google Cloud. It still checks formats,
# so the name of a fake account needs 6 to 30 characters, like a real one.
mock_provider "google" {}

override_resource {
  target = google_service_account.worker
  values = {
    name   = "projects/test-project/serviceAccounts/yns-worker-runtime@test-project.iam.gserviceaccount.com"
    email  = "yns-worker-runtime@test-project.iam.gserviceaccount.com"
    member = "serviceAccount:yns-worker-runtime@test-project.iam.gserviceaccount.com"
  }
}

override_resource {
  target = google_service_account.task_caller
  values = {
    name   = "projects/test-project/serviceAccounts/yns-task-caller@test-project.iam.gserviceaccount.com"
    email  = "yns-task-caller@test-project.iam.gserviceaccount.com"
    member = "serviceAccount:yns-task-caller@test-project.iam.gserviceaccount.com"
  }
}

override_resource {
  target = google_service_account.web
  values = {
    name   = "projects/test-project/serviceAccounts/yns-web-runtime@test-project.iam.gserviceaccount.com"
    email  = "yns-web-runtime@test-project.iam.gserviceaccount.com"
    member = "serviceAccount:yns-web-runtime@test-project.iam.gserviceaccount.com"
  }
}

override_data {
  target = data.google_project.current
  values = {
    number = "123456789012"
  }
}

variables {
  project_id                     = "test-project"
  api_service_account_email      = "yns-api-runtime@test-project.iam.gserviceaccount.com"
  deployer_service_account_email = "github-deployer@test-project.iam.gserviceaccount.com"
  worker_image                   = "example/yns-api:first"
}

run "only_the_caller_may_invoke" {
  command = apply

  assert {
    condition     = google_cloud_run_v2_service_iam_member.caller_invokes_worker.member == "serviceAccount:yns-task-caller@test-project.iam.gserviceaccount.com"
    error_message = "The worker's invoker must be the task caller account."
  }

  assert {
    condition = (
      google_cloud_run_v2_service_iam_member.caller_invokes_worker.role == "roles/run.invoker" &&
      google_cloud_run_v2_service_iam_member.caller_invokes_worker.name == google_cloud_run_v2_service.worker.name
    )
    error_message = "The caller account must be able to invoke the worker, and only that."
  }

  assert {
    condition     = google_service_account_iam_member.cloud_tasks_signs_as_caller.service_account_id == google_service_account.task_caller.name
    error_message = "Cloud Tasks may act only as the task caller account."
  }

  assert {
    condition     = google_service_account_iam_member.cloud_tasks_signs_as_caller.member == "serviceAccount:service-123456789012@gcp-sa-cloudtasks.iam.gserviceaccount.com"
    error_message = "Only Google's Cloud Tasks account may sign as the task caller."
  }

  assert {
    condition     = google_cloud_run_v2_service.worker.invoker_iam_disabled == false
    error_message = "The worker's IAM check must stay on."
  }
}

run "the_sweep_calls_the_worker" {
  command = apply

  assert {
    condition     = google_cloud_scheduler_job.sweep.schedule == "*/2 * * * *"
    error_message = "The sweep must run every 2 minutes."
  }

  assert {
    condition = (
      google_cloud_scheduler_job.sweep.http_target[0].http_method == "POST" &&
      google_cloud_scheduler_job.sweep.http_target[0].uri == "${google_cloud_run_v2_service.worker.uri}/tasks/sweep"
    )
    error_message = "The sweep must POST to /tasks/sweep on the worker."
  }

  assert {
    condition = (
      google_cloud_scheduler_job.sweep.http_target[0].oidc_token[0].service_account_email == google_service_account.task_caller.email &&
      google_cloud_scheduler_job.sweep.http_target[0].oidc_token[0].audience == google_cloud_run_v2_service.worker.uri
    )
    error_message = "The sweep must sign in to the worker as the caller account."
  }

  assert {
    condition     = contains(keys(google_project_service.required), "cloudscheduler.googleapis.com")
    error_message = "The Scheduler API must be enabled."
  }
}

run "the_worker_can_queue_tasks" {
  command = apply

  assert {
    condition = (
      google_cloud_tasks_queue_iam_member.worker_enqueues.role == "roles/cloudtasks.enqueuer" &&
      google_cloud_tasks_queue_iam_member.worker_enqueues.name == google_cloud_tasks_queue.scoring.name &&
      google_cloud_tasks_queue_iam_member.worker_enqueues.member == google_service_account.worker.member &&
      google_service_account_iam_member.worker_acts_as_caller.role == "roles/iam.serviceAccountUser" &&
      google_service_account_iam_member.worker_acts_as_caller.member == google_service_account.worker.member &&
      google_service_account_iam_member.worker_acts_as_caller.service_account_id == google_service_account.task_caller.name
    )
    error_message = "The worker must be able to add tasks signed as the caller account."
  }

  assert {
    condition = alltrue([
      for name, value in {
        SCORING_MODE           = "queue"
        SCORING_WORKER_URL     = "https://yns-worker-123456789012.us-central1.run.app"
        SCORING_CALLER_ACCOUNT = google_service_account.task_caller.email
        SCORING_QUEUE          = google_cloud_tasks_queue.scoring.id
        } : contains(
        [for env in google_cloud_run_v2_service.worker.template[0].containers[0].env : "${env.name}=${env.value}" if startswith(env.name, "SCORING_")],
        "${name}=${value}",
      )
    ])
    error_message = "The worker needs the settings for queueing tasks."
  }

  assert {
    condition = contains(
      [for env in google_cloud_run_v2_service.worker.template[0].containers[0].env : "${env.name}=${env.value}" if env.name == "GEMINI_MAX_CONCURRENT"],
      "GEMINI_MAX_CONCURRENT=${var.worker_concurrency}",
    )
    error_message = "The worker's Gemini cap must match its concurrency."
  }
}

run "timeout_fits_the_report" {
  command = plan

  assert {
    condition     = google_cloud_run_v2_service.worker.template[0].timeout == "90s"
    error_message = "The worker's request timeout must be 90 seconds."
  }
}

run "timeout_must_be_shorter_than_the_report_lease" {
  command = plan

  variables {
    worker_timeout_seconds = 120
  }

  expect_failures = [var.worker_timeout_seconds]
}

run "a_give_up_raises_an_alert" {
  command = plan

  assert {
    condition = (
      trimspace(replace(google_monitoring_alert_policy.sweep_gave_up.conditions[0].condition_matched_log[0].filter, "/\\s+/", " ")) ==
      "resource.type = \"cloud_run_revision\" AND resource.labels.service_name = \"yns-worker\" AND jsonPayload.event = \"sweep_gave_up\""
    )
    error_message = "The alert must match the sweep_gave_up log event."
  }
}

run "image_changes_are_ignored" {
  command = plan

  variables {
    worker_image = "example/yns-api:second"
  }

  assert {
    condition     = google_cloud_run_v2_service.worker.template[0].containers[0].image == "example/yns-api:first"
    error_message = "Terraform must not undo a deployed image."
  }
}
