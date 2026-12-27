# Github actionsのTerraform plan用サービスアカウント
resource "google_service_account" "terraform_plan" {
  account_id   = "gamecompass-tf-plan"
  display_name = "GameCompass Terraform Plan"
  description  = "GitHub ActionsでTerraform planを実行するためのサービスアカウント"

  depends_on = [
    # APIが有効になってから
    google_project_service.github_actions["iam.googleapis.com"]
  ]
}

# Github actionsのTerraform apply用サービスアカウント
resource "google_service_account" "terraform_apply" {
  account_id   = "gamecompass-tf-apply"
  display_name = "GameCompass Terraform Apply"
  description  = "GitHub ActionsでTerraform applyを実行するためのサービスアカウント"

  depends_on = [
    # APIが有効になってから
    google_project_service.github_actions["iam.googleapis.com"]
  ]
}

# Cloud Run Jobs でニュースを収集する実行用サービスアカウント
resource "google_service_account" "collector" {
  account_id   = "gamecompass-collector"
  display_name = "GameCompass Collector"
  description  = "ゲームのお知らせを収集し、Firestore に保存するジョブの実行用"

  depends_on = [google_project_service.github_actions["iam.googleapis.com"]]
}
