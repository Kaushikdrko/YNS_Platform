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
    condition     = google_project_iam_member.caller_invokes_worker.member == "serviceAccount:yns-task-caller@test-project.iam.gserviceaccount.com"
    error_message = "The worker's invoker must be the task caller account."
  }

  assert {
    condition     = google_project_iam_member.caller_invokes_worker.role == "roles/run.invoker"
    error_message = "The caller account must be able to invoke the worker, and only that."
  }

  assert {
    condition = (
      google_project_iam_member.worker_database_url.role == "roles/secretmanager.secretAccessor" &&
      google_project_iam_member.worker_database_url.member == google_service_account.worker.member &&
      google_project_iam_member.worker_database_url.condition[0].expression == "resource.type == \"secretmanager.googleapis.com/SecretVersion\" && resource.name.startsWith(\"projects/123456789012/secrets/database-url/versions/\")"
    )
    error_message = "The worker must be able to read the database secret and no other."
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
    condition     = google_cloud_scheduler_job.sweep.paused == true
    error_message = "The sweep must be created paused."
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
      google_project_iam_member.enqueues["worker"].role == "roles/cloudtasks.enqueuer" &&
      google_project_iam_member.enqueues["api"].role == "roles/cloudtasks.enqueuer" &&
      google_project_iam_member.enqueues["api"].member == "serviceAccount:${var.api_service_account_email}" &&
      google_project_iam_member.enqueues["worker"].member == google_service_account.worker.member &&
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

run "the_defaults_add_nothing_to_the_worker" {
  command = apply

  assert {
    condition = toset([for env in google_cloud_run_v2_service.worker.template[0].containers[0].env : env.name]) == toset([
      "GCP_PROJECT_ID", "GCP_LOCATION", "GEMINI_MODEL", "GEMINI_MAX_CONCURRENT", "SCORING_MODE",
      "SCORING_QUEUE", "SCORING_WORKER_URL", "SCORING_CALLER_ACCOUNT", "DATABASE_URL",
    ])
    error_message = "By default the worker must get no pool, test, tracing or report queue setting."
  }

  assert {
    condition = (
      google_cloud_run_v2_service.worker.template[0].scaling[0].min_instance_count == 0 &&
      google_cloud_run_v2_service.worker.template[0].scaling[0].max_instance_count == 2 &&
      google_cloud_run_v2_service.worker.template[0].max_instance_request_concurrency == 10
    )
    error_message = "The worker's default limits changed."
  }

  assert {
    condition = (
      google_cloud_tasks_queue.scoring.rate_limits[0].max_dispatches_per_second == 5 &&
      google_cloud_tasks_queue.scoring.rate_limits[0].max_concurrent_dispatches == 10 &&
      length(google_cloud_tasks_queue.reports) == 0 &&
      output.report_queue == ""
    )
    error_message = "By default there must be one queue, with the limits from the load test."
  }

  assert {
    condition = alltrue([
      for policy in [google_monitoring_alert_policy.worker_failures, google_monitoring_alert_policy.queue_not_draining] :
      strcontains(policy.conditions[0].condition_threshold[0].filter, "AND resource.labels.queue_id = \"scoring\"\n")
    ])
    error_message = "By default the alerts must watch the scoring queue only."
  }
}

run "the_scaling_tests_can_change_the_worker" {
  command = apply

  variables {
    project_id              = "yns-interview-staging"
    gemini_model            = "simulated"
    fake_gemini             = true
    worker_exit_after_claim = true
    worker_db_pool_size     = 3
    worker_db_max_overflow  = 0
    worker_min_instances    = 1
    worker_tracing          = "log"
  }

  assert {
    condition = alltrue([
      for setting in ["FAKE_GEMINI=true", "WORKER_EXIT_AFTER_CLAIM=true", "DB_POOL_SIZE=3", "DB_MAX_OVERFLOW=0", "GEMINI_MODEL=simulated", "TRACING=log"] :
      contains(
        # DATABASE_URL comes from a secret, so it has no value here.
        [for env in google_cloud_run_v2_service.worker.template[0].containers[0].env : "${env.name}=${env.value}" if env.value != null],
        setting,
      )
    ])
    error_message = "The worker must get each setting that is used."
  }

  assert {
    condition     = google_cloud_run_v2_service.worker.template[0].scaling[0].min_instance_count == 1
    error_message = "The worker's minimum instances must follow the variable."
  }
}

run "worker_tracing_is_off_or_log" {
  command = plan

  variables {
    worker_tracing = "file"
  }

  expect_failures = [var.worker_tracing]
}

run "test_settings_are_refused_outside_staging" {
  command = plan

  variables {
    gemini_model            = "simulated"
    fake_gemini             = true
    worker_exit_after_claim = true
  }

  expect_failures = [var.fake_gemini, var.worker_exit_after_claim]
}

run "simulated_scores_need_the_simulated_model" {
  command = plan

  variables {
    project_id  = "yns-interview-staging"
    fake_gemini = true
  }

  expect_failures = [var.fake_gemini]
}

run "an_unused_report_queue_changes_nothing_else" {
  command = apply

  variables {
    report_queue_name = "reports"
  }

  assert {
    condition = (
      length(google_cloud_tasks_queue.reports) == 1 &&
      google_cloud_tasks_queue.scoring.rate_limits[0].max_dispatches_per_second == 5 &&
      google_cloud_tasks_queue.scoring.rate_limits[0].max_concurrent_dispatches == 10 &&
      !contains([for env in google_cloud_run_v2_service.worker.template[0].containers[0].env : env.name], "REPORT_QUEUE") &&
      output.report_queue == ""
    )
    error_message = "Creating the report queue must not send anything to it or slow scoring."
  }
}

run "two_queues_have_the_capacity_of_one" {
  command = apply

  variables {
    report_queue_name   = "reports"
    report_queue_in_use = true
  }

  assert {
    condition = (
      google_cloud_tasks_queue.scoring.rate_limits[0].max_dispatches_per_second + google_cloud_tasks_queue.reports[0].rate_limits[0].max_dispatches_per_second == var.queue_max_dispatches_per_second &&
      google_cloud_tasks_queue.scoring.rate_limits[0].max_concurrent_dispatches + google_cloud_tasks_queue.reports[0].rate_limits[0].max_concurrent_dispatches == var.queue_max_concurrent_dispatches
    )
    error_message = "Together the two queues must have the limits of the single one."
  }

  assert {
    condition = (
      contains(
        [for env in google_cloud_run_v2_service.worker.template[0].containers[0].env : env.value if env.name == "REPORT_QUEUE"],
        google_cloud_tasks_queue.reports[0].id,
      ) &&
      output.report_queue == google_cloud_tasks_queue.reports[0].id
    )
    error_message = "The worker and the API must be told where reports go."
  }

  assert {
    condition = alltrue([
      for policy in [google_monitoring_alert_policy.worker_failures, google_monitoring_alert_policy.queue_not_draining] :
      strcontains(policy.conditions[0].condition_threshold[0].filter, "one_of(\"scoring\", \"reports\")")
    ])
    error_message = "The alerts must watch both queues."
  }
}

run "a_report_queue_must_exist_before_it_is_used" {
  command = plan

  variables {
    report_queue_in_use = true
  }

  expect_failures = [var.report_queue_in_use]
}

run "reports_cannot_take_every_place" {
  command = plan

  variables {
    report_queue_name                      = "reports"
    report_queue_in_use                    = true
    report_queue_max_concurrent_dispatches = 10
  }

  expect_failures = [var.report_queue_max_concurrent_dispatches]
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
