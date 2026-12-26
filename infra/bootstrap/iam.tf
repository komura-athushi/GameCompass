# GitHub Actions からのサービスアカウント利用（WIF）
# workload_identity.tf で判定した operation に応じて、利用できるアカウントを分ける。

# PR の変更確認には plan 用アカウントを使用する。
resource "google_service_account_iam_member" "terraform_plan_wif" {
  service_account_id = google_service_account.terraform_plan.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.operation/plan"
}

# main へのマージ後は apply 用アカウントを使用する。
resource "google_service_account_iam_member" "terraform_apply_wif" {
  service_account_id = google_service_account.terraform_apply.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.operation/apply"
}

# Cloud Storage の Terraform state へのアクセス
# bootstrap と application は同じバケットを使うため、オブジェクトへのアクセスは
# infra/application/backend.tf の prefix に合わせて application/ 配下に限定する。
locals {
  state_bucket = "projects/_/buckets/${google_storage_bucket.terraform_state.name}"
  state_prefix = "${local.state_bucket}/objects/application/"
}

# plan と apply に共通する一覧取得はバケット単位で許可する。
# 一覧には bootstrap/ も含まれるが、その中のファイルを読み取る権限は付与しない。

# plan は既存の state を読み取る。
resource "google_storage_bucket_iam_member" "terraform_plan_viewer" {
  bucket = google_storage_bucket.terraform_state.name
  role   = "roles/storage.objectViewer"
  member = google_service_account.terraform_plan.member

  condition {
    title = "read-application-state"

    expression = <<-EOT
      resource.name == '${local.state_bucket}' ||
      resource.name.startsWith('${local.state_prefix}')
    EOT
  }
}

# plan でもロックの取得・解放が必要なため、書き込みは .tflock に限定する。
resource "google_storage_bucket_iam_member" "terraform_plan_lock" {
  bucket = google_storage_bucket.terraform_state.name
  role   = "roles/storage.objectUser"
  member = google_service_account.terraform_plan.member

  condition {
    title = "manage-application-lock"

    expression = <<-EOT
      resource.name.startsWith('${local.state_prefix}') &&
      resource.name.endsWith('.tflock')
    EOT
  }
}

# apply はロック操作に加え、変更結果を state に書き戻す。
resource "google_storage_bucket_iam_member" "terraform_apply_state" {
  bucket = google_storage_bucket.terraform_state.name
  role   = "roles/storage.objectUser"
  member = google_service_account.terraform_apply.member

  condition {
    title = "manage-application-state"

    expression = <<-EOT
      resource.name == '${local.state_bucket}' ||
      resource.name.startsWith('${local.state_prefix}')
    EOT
  }
}

# GitHub Actions の各サービスアカウントに custom_roles.tf で定義したロールを付与する。
resource "google_project_iam_member" "terraform_plan" {
  project = var.project_id
  role    = google_project_iam_custom_role.terraform_plan.name
  member  = google_service_account.terraform_plan.member

  depends_on = [google_project_service.github_actions["cloudresourcemanager.googleapis.com"]]
}

resource "google_project_iam_member" "terraform_apply" {
  project = var.project_id
  role    = google_project_iam_custom_role.terraform_apply.name
  member  = google_service_account.terraform_apply.member

  depends_on = [google_project_service.github_actions["cloudresourcemanager.googleapis.com"]]
}
