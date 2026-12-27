# API キーの値は手動でバージョンとして登録し、Terraform state に含めない。
resource "google_secret_manager_secret" "collector" {
  for_each = {
    tavily = "gamecompass-tavily-api-key"
    openai = "gamecompass-openai-api-key"
  }

  secret_id = each.value

  replication {
    auto {}
  }

  lifecycle {
    prevent_destroy = true
  }

  depends_on = [google_project_service.secret_manager]
}
