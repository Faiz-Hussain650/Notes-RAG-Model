resource "aws_ecr_repository" "rag_registry" {
  name = "rag_codebase"
  image_scanning_configuration {
    scan_on_push = true
  }
  image_tag_mutability = "MUTABLE"
  force_delete         = true
}

# Tells the GitHub workflows that there is a repository to push to
resource "terraform_data" "github_trigger" {
  count            = nonsensitive(var.GITHUB_TOKEN != "") ? 1 : 0
  triggers_replace = [aws_ecr_repository.rag_registry.repository_url]

  provisioner "local-exec" {
    command = <<-EOT
      curl --fail --silent --show-error -X POST \
        -H "Accept: application/vnd.github+json" \
        -H "Authorization: Bearer $GITHUB_TOKEN" \
        -d '{"event_type": "ecr-ready"}' \
        https://api.github.com/repos/Faiz-Hussain650/Notes-RAG-Model/dispatches
    EOT

    environment = {
      GITHUB_TOKEN = var.GITHUB_TOKEN
    }
  }
}
