variable "github_sub_prefix" {
  description = <<-EOT
    Who GitHub says it is when it logs in. Repos made after 15 July 2026 have
    numeric ids in it: repo:OWNER@OWNER_ID/REPO@REPO_ID. Get yours with
    gh api repos/OWNER/REPO/actions/oidc/customization/sub --jq .sub_claim_prefix
  EOT
  type        = string
}
