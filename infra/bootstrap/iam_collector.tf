# 収集用のシークレットごとに参照を許可する。
resource "google_secret_manager_secret_iam_member" "collector" {
  for_each = google_secret_manager_secret.collector

  secret_id = each.value.id
  role      = "roles/secretmanager.secretAccessor"
  member    = google_service_account.collector.member
}

# infra/application で管理する Firestore の (default) データベースに限定する。
resource "google_project_iam_member" "collector_firestore" {
  project = var.project_id
  role    = "roles/datastore.user"
  member  = google_service_account.collector.member

  condition {
    title      = "access-default-firestore"
    expression = "resource.name == 'projects/${var.project_id}/databases/(default)'"
  }

  depends_on = [google_project_service.github_actions["cloudresourcemanager.googleapis.com"]]
}
