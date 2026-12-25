terraform {
  required_version = "~> 1.17"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 7.0"
    }
  }

  # The bucket is given at `terraform init`, one per environment. See docs/infra.md.
  backend "gcs" {}
}

provider "google" {
  project = var.project_id
  region  = var.region
}
