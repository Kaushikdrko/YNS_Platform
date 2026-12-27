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

variable "worker_min_instances" {
  description = "Instances kept warm. Above 0 costs money all the time."
  type        = number
  default     = 0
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

# Database connections per worker instance: the pool plus the overflow. Null leaves the
# app's own defaults, 5 and 10. See "Connection budget" in docs/infra.md.

variable "worker_db_pool_size" {
  type    = number
  default = null

  validation {
    condition     = var.worker_db_pool_size == null ? true : var.worker_db_pool_size >= 1
    error_message = "The pool needs at least 1 connection. The app refuses to start with 0."
  }
}

variable "worker_db_max_overflow" {
  type    = number
  default = null

  validation {
    condition     = var.worker_db_max_overflow == null ? true : var.worker_db_max_overflow >= 0
    error_message = "The overflow must be 0 or more."
  }
}

# --- Staging only: the scaling tests and the recovery drill ---

# The app refuses to start with these on in another project. Failing here is sooner and clearer.

variable "fake_gemini" {
  description = "Simulated replies instead of Gemini's. Also set gemini_model to \"simulated\"."
  type        = bool
  default     = false

  validation {
    condition     = !var.fake_gemini || (var.project_id == "yns-interview-staging" && var.gemini_model == "simulated")
    error_message = "fake_gemini is only for yns-interview-staging, and needs gemini_model = \"simulated\"."
  }
}

variable "worker_exit_after_claim" {
  description = "The worker exits after it first claims an answer or a report."
  type        = bool
  default     = false

  validation {
    condition     = !var.worker_exit_after_claim || var.project_id == "yns-interview-staging"
    error_message = "worker_exit_after_claim is only for yns-interview-staging."
  }
}

variable "worker_tracing" {
  description = "With log, the worker writes each trace span to its log. The API needs TRACING=log too."
  type        = string
  default     = "off"

  validation {
    condition     = contains(["off", "log"], var.worker_tracing)
    error_message = "worker_tracing must be \"off\" or \"log\"."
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

# --- A queue of its own for reports, off by default ---

# Creating it and using it are separate, because a deleted queue's name can't be reused for
# days. Create it once, then switch `report_queue_in_use` to compare the two setups.

variable "report_queue_name" {
  description = "Creates the queue. Empty means there is none."
  type        = string
  default     = ""

  validation {
    condition     = var.report_queue_name == "" || var.report_queue_name != var.queue_name
    error_message = "The report queue needs a name of its own."
  }
}

variable "report_queue_in_use" {
  description = "Sends reports to it. The API needs the same setting: see the report_queue output."
  type        = bool
  default     = false

  validation {
    condition     = !var.report_queue_in_use || var.report_queue_name != ""
    error_message = "Set report_queue_name first."
  }
}

# While it is in use, its limits are taken out of the queue limits above. So those stay the
# total, and both setups have the same capacity.

variable "report_queue_max_dispatches_per_second" {
  type    = number
  default = 2.5

  validation {
    condition = (
      var.report_queue_max_dispatches_per_second > 0 &&
      (!var.report_queue_in_use || var.report_queue_max_dispatches_per_second < var.queue_max_dispatches_per_second)
    )
    error_message = "This must be above 0 and leave some of queue_max_dispatches_per_second for scoring."
  }
}

variable "report_queue_max_concurrent_dispatches" {
  type    = number
  default = 5

  validation {
    condition = (
      var.report_queue_max_concurrent_dispatches >= 1 &&
      (!var.report_queue_in_use || var.report_queue_max_concurrent_dispatches < var.queue_max_concurrent_dispatches)
    )
    error_message = "This must be at least 1 and leave some of queue_max_concurrent_dispatches for scoring."
  }
}

# --- Alerts ---

variable "alert_email" {
  description = "Where alerts are sent. Empty means alerts only show in the console."
  type        = string
  default     = ""
}
