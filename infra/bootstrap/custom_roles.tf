# infra/application の管理対象を plan と apply の両方で確認する。
# state バケットへのアクセスと WIF の設定は iam.tf で管理する。
locals {
  terraform_read_permissions = [
    "resourcemanager.projects.get",
    "serviceusage.services.get",
    "serviceusage.services.list",
    "serviceusage.services.use",
    # Firestore のデータベース設定のみ参照し、ドキュメントは読み取らない。
    "datastore.databases.getMetadata",
    # Artifact Registry のリポジトリ設定を参照する。
    "artifactregistry.repositories.get",
  ]
}

resource "google_project_iam_custom_role" "terraform_plan" {
  project     = var.project_id
  role_id     = "gamecompassTerraformPlan"
  title       = "GameCompass Terraform Plan"
  description = "GitHub Actions の PR で Terraform 管理対象リソースの設定を確認する。"
  permissions = local.terraform_read_permissions

  depends_on = [google_project_service.github_actions["iam.googleapis.com"]]
}

resource "google_project_iam_custom_role" "terraform_apply" {
  project     = var.project_id
  role_id     = "gamecompassTerraformApply"
  title       = "GameCompass Terraform Apply"
  description = "main へのマージ後に Terraform 管理対象リソースを作成・更新する。"

  permissions = concat(local.terraform_read_permissions, [
    # disable_on_destroy = false のため、API の無効化は許可しない。
    "serviceusage.services.enable",
    "serviceusage.operations.get",
    # データベースの削除は許可しない。非同期処理は完了まで確認する。
    "datastore.databases.create",
    "datastore.databases.update",
    "datastore.operations.get",
    # Artifact Registry のリポジトリを作成・更新する。
    "artifactregistry.repositories.create",
    "artifactregistry.repositories.update",
  ])

  depends_on = [google_project_service.github_actions["iam.googleapis.com"]]
}
