variable "project_id" {
  description = "Google Cloud Project ID"
  type        = string
}

variable "state_bucket_name" {
  description = "Terraform state bucket name (must match bucket in ../backend.hcl)"
  type        = string
}

variable "region" {
  description = "Google Cloud Region"
  type        = string
  default     = "asia-northeast1"
}

variable "github_owner_id" {
  description = "GitHub repository owner ID"
  type        = string
}

variable "github_repository_id" {
  description = "GitHub repository ID"
  type        = string
}
