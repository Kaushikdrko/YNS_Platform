# --- Environment ---

variable "project_id" {
  description = "Google Cloud project to build in. No default, so an environment is never picked by accident."
  type        = string
}

variable "region" {
  description = "Region of the queue, the worker and the existing database."
  type        = string
  default     = "us-central1"
}

# --- Names of the new things ---

variable "queue_name" {
  type    = string
  default = "scoring"
}

variable "worker_service_name" {
  type    = string
  default = "yns-worker"
}

variable "worker_account_id" {
  type    = string
  default = "yns-worker-runtime"
}

variable "caller_account_id" {
  type    = string
  default = "yns-task-caller"
}

variable "sweep_job_name" {
  type    = string
  default = "yns-sweep"
}

variable "web_account_id" {
  type    = string
  default = "yns-web-runtime"
}

# --- Existing things: referred to, never managed ---

variable "api_service_account_email" {
  description = "The account the API already runs as."
  type        = string
}

variable "deployer_service_account_email" {
  description = "The account the deploy workflow signs in as."
  type        = string
}

variable "database_url_secret_id" {
  description = "Existing Secret Manager secret that holds DATABASE_URL."
  type        = string
  default     = "database-url"
}

variable "cloud_sql_instance_name" {
  description = "Existing Cloud SQL instance."
  type        = string
  default     = "yns-interview-postgres"
}

# --- Worker ---

variable "worker_image" {
  description = "An API image that already exists. Used only to create the worker; later image changes are ignored."
  type        = string
}

variable "gcp_location" {
  description = "Gemini location. Keep the same as the API (deploy.yml)."
  type        = string
  default     = "us"
}

variable "gemini_model" {
  description = "Gemini model. Keep the same as the API (deploy.yml)."
  type        = string
  default     = "gemini-3.5-flash-lite"
}

# Limits from the load test of 24 December 2026 (docs/infra.md). Each instance can
# hold up to 15 database connections (SQLAlchemy's default pool), and 20 requests
# at once used all 15. So stay at 10 unless the pool grows too.
variable "worker_max_instances" {
  type    = number
  default = 2
}

variable "worker_concurrency" {
  description = "Requests one worker instance handles at once."
  type        = number
  default     = 10
}

variable "worker_timeout_seconds" {
  description = "Cloud Run request timeout. Writing a report may take 60 seconds."
  type        = number
  default     = 90

  validation {
    # A report's lease is 120 seconds and must outlast the request. Tasks use
    # Cloud Tasks' default dispatch deadline of 600 seconds, which covers this.
    condition     = var.worker_timeout_seconds > 60 && var.worker_timeout_seconds < 120
    error_message = "The timeout must be above 60 seconds and below the 120-second report lease."
  }
}

# --- Queue limits ---

# One answer takes about 2 seconds, so 10 at once is about 5 a second.

variable "queue_max_dispatches_per_second" {
  type    = number
  default = 5
}

variable "queue_max_concurrent_dispatches" {
  type    = number
  default = 10
}

variable "queue_max_attempts" {
  type    = number
  default = 6

  validation {
    condition     = var.queue_max_attempts >= 1
    error_message = "Use a limited number of attempts: each one can make paid Gemini calls."
  }
}

variable "queue_min_backoff_seconds" {
  type    = number
  default = 10
}

variable "queue_max_backoff_seconds" {
  type    = number
  default = 300
}

variable "queue_max_doublings" {
  type    = number
  default = 4
}

# --- Alerts ---

variable "alert_email" {
  description = "Where alerts are sent. Empty means alerts only show in the console."
  type        = string
  default     = ""
}
