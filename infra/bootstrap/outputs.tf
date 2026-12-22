output "uploads_bucket" {
  value = aws_s3_bucket.uploads.bucket
}

output "alb_bucket" {
  value = aws_s3_bucket.alb.bucket
}

output "task_role_arn" {
  value = aws_iam_role.task.arn
}

output "github_role_arn" {
  value = aws_iam_role.github.arn
}
