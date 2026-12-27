resource "google_artifact_registry_repository" "gamecompass" {
  location      = var.region
  repository_id = "gamecompass"
  description   = "GameCompassのコンテナイメージを管理するリポジトリ"
  format        = "DOCKER"
  mode          = "STANDARD_REPOSITORY"

  lifecycle {
    # 削除/再作成を禁止、Destoryしてもエラーとなるように
    prevent_destroy = true
  }

  depends_on = [
    google_project_service.artifact_registry
  ]
}
