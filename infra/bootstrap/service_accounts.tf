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
