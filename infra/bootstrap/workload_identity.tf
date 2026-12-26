# Workload Identity Pool
resource "google_iam_workload_identity_pool" "github" {
  workload_identity_pool_id = "github-actions"
  display_name              = "GitHub Actions"
  description               = "GameCompassのGitHub Actions用"

  depends_on = [
    google_project_service.github_actions
  ]
}

# Workload Identity Provider
resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  display_name                       = "GitHub OIDC"

  attribute_mapping = {
    "google.subject"          = "assertion.sub"
    "attribute.repository_id" = "assertion.repository_id"
    "attribute.ref"           = "assertion.ref"
    "attribute.event_name"    = "assertion.event_name"
    "attribute.operation"     = "assertion.ref == 'refs/heads/main' ? 'apply' : 'plan'"
  }

  attribute_condition = <<-EOT
    assertion.repository_owner_id == '${var.github_owner_id}' &&
    assertion.repository_id == '${var.github_repository_id}' &&
    assertion.actor_id == '${var.github_owner_id}' &&
    assertion.event_name == 'pull_request' &&
    (
      assertion.ref.startsWith('refs/pull/') ||
      assertion.ref == 'refs/heads/main'
    )
  EOT

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}
