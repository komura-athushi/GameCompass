terraform {
  backend "gcs" {
    bucket = ""
    prefix = "application"
  }
}
