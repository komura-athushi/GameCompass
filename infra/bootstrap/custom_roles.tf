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
  ]
}

resource "google_project_iam_custom_role" "terraform_plan" {
  project     = var.project_id
  role_id     = "gamecompassTerraformPlan"
  title       = "GameCompass Terraform Plan"
  description = "GitHub Actions の PR で API の有効化状況と Firestore の設定を確認する。"
  permissions = local.terraform_read_permissions

  depends_on = [google_project_service.github_actions["iam.googleapis.com"]]
}

resource "google_project_iam_custom_role" "terraform_apply" {
  project     = var.project_id
  role_id     = "gamecompassTerraformApply"
  title       = "GameCompass Terraform Apply"
  description = "main へのマージ後に API を有効化し、Firestore のデータベースを作成・更新する。"

  permissions = concat(local.terraform_read_permissions, [
    # disable_on_destroy = false のため、API の無効化は許可しない。
    "serviceusage.services.enable",
    "serviceusage.operations.get",
    # データベースの削除は許可しない。非同期処理は完了まで確認する。
    "datastore.databases.create",
    "datastore.databases.update",
    "datastore.operations.get",
  ])

  depends_on = [google_project_service.github_actions["iam.googleapis.com"]]
}
