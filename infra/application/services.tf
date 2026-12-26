resource "google_project_service" "firestore" {
  # firestoreAPIを有効化
  service = "firestore.googleapis.com"

  # Terraform管理外となっても削除しないようにする
  disable_on_destroy = false
}
