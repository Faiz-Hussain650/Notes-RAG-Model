# Things that have to exist before the main stack: buckets, IAM roles and the
# GitHub login. Cheap to keep around, so it has its own state and survives a
# "terraform destroy" of the expensive part.

terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.71.0"
    }
  }
}

provider "aws" {
  region = "ap-south-1"
}

data "aws_caller_identity" "current" {}

locals {
  account_id = data.aws_caller_identity.current.account_id
}

# Uploaded PDFs

resource "aws_s3_bucket" "uploads" {
  bucket        = "notes-rag-uploads-${local.account_id}"
  force_destroy = true
}

resource "aws_s3_bucket_lifecycle_configuration" "uploads" {
  bucket = aws_s3_bucket.uploads.id

  rule {
    id     = "delete-old-uploads"
    status = "Enabled"
    filter {
      prefix = "upload/"
    }
    expiration {
      days = 2 # the vectors only live for a day
    }
  }
}

# ALB access logs, plus the Cloudflare CA that the ALB checks clients against

resource "aws_s3_bucket" "alb" {
  bucket        = "notes-rag-alb-${local.account_id}"
  force_destroy = true
}

resource "aws_s3_bucket_policy" "alb_logs" {
  bucket = aws_s3_bucket.alb.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "logdelivery.elasticloadbalancing.amazonaws.com" }
      Action    = "s3:PutObject"
      Resource  = "${aws_s3_bucket.alb.arn}/rag-alb/AWSLogs/${local.account_id}/*"
    }]
  })
}

resource "aws_s3_object" "cloudflare_ca" {
  bucket = aws_s3_bucket.alb.id
  key    = "cloudflare-ca.pem"
  source = "${path.module}/cloudflare-ca.pem"
  etag   = filemd5("${path.module}/cloudflare-ca.pem")
}

# What the containers are allowed to do

resource "aws_iam_role" "task" {
  name = "rag-application-task-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "task" {
  name = "uploads-and-ecs-exec"
  role = aws_iam_role.task.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = "${aws_s3_bucket.uploads.arn}/*"
      },
      {
        # for "aws ecs execute-command"
        Effect = "Allow"
        Action = [
          "ssmmessages:CreateControlChannel",
          "ssmmessages:CreateDataChannel",
          "ssmmessages:OpenControlChannel",
          "ssmmessages:OpenDataChannel",
        ]
        Resource = "*"
      },
    ]
  })
}

# Same S3 access for running the project on a laptop. The access key is made by
# hand so that it doesn't end up in the Terraform state.

resource "aws_iam_user" "local_dev" {
  name          = "notes-rag-local"
  force_destroy = true # also removes the hand-made key
}

resource "aws_iam_user_policy" "local_dev" {
  name = "uploads"
  user = aws_iam_user.local_dev.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:GetObject", "s3:PutObject"]
      Resource = "${aws_s3_bucket.uploads.arn}/*"
    }]
  })
}

# GitHub Actions pushes images with this role, no AWS keys stored in GitHub

resource "aws_iam_openid_connect_provider" "github" {
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

resource "aws_iam_role" "github" {
  name = "rag-github-actions"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Federated = aws_iam_openid_connect_provider.github.arn }
      Action    = "sts:AssumeRoleWithWebIdentity"
      Condition = {
        StringEquals = {
          "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
          "token.actions.githubusercontent.com:sub" = "${var.github_sub_prefix}:ref:refs/heads/main"
        }
      }
    }]
  })
}

resource "aws_iam_role_policy" "github" {
  name = "push-images"
  role = aws_iam_role.github.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = "ecr:GetAuthorizationToken"
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:BatchGetImage",
          "ecr:CompleteLayerUpload",
          "ecr:GetDownloadUrlForLayer",
          "ecr:InitiateLayerUpload",
          "ecr:PutImage",
          "ecr:UploadLayerPart",
        ]
        Resource = "arn:aws:ecr:ap-south-1:${local.account_id}:repository/rag_codebase"
      },
    ]
  })
}
