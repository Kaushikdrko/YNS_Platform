output "scoring_queue" {
  description = "SCORING_QUEUE for the API."
  value       = google_cloud_tasks_queue.scoring.id
}

output "scoring_worker_url" {
  description = "SCORING_WORKER_URL for the API."
  value       = google_cloud_run_v2_service.worker.uri
}

output "scoring_caller_account" {
  description = "SCORING_CALLER_ACCOUNT for the API."
  value       = google_service_account.task_caller.email
}

output "web_service_account" {
  description = "Account to deploy yns-web with."
  value       = google_service_account.web.email
}
