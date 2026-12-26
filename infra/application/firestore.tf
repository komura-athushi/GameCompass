resource "google_firestore_database" "default" {
  name        = "(default)"
  location_id = var.region
  # Nativeモード
  type = "FIRESTORE_NATIVE"
  # Standardエディション
  database_edition = "STANDARD"

  # destroy時に削除
  deletion_policy = "DELETE"
  # Terraformによる削除・再作成を禁止
  delete_protection_state = "DELETE_PROTECTION_ENABLED"

  lifecycle {
    # 削除/再作成を禁止、Destoryしてもエラーとなるように
    prevent_destroy = true
  }

  depends_on = [
    google_project_service.firestore
  ]
}