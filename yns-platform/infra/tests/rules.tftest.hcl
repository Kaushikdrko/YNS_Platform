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
