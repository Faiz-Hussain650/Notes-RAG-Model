terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.71.0"
    }
    cloudflare = {
      source  = "cloudflare/cloudflare"
      version = "5.28.1"
    }
  }
}

provider "aws" {
  region = "ap-south-1"
}

provider "cloudflare" {
  api_token = var.cloudflare_api
}

locals {
  app_host = "rag-app.${var.domain}"
  api_host = "rag-api.${var.domain}"
}

# The frontend is on Cloudflare Pages. frontend-s3/ is the older S3 + CloudFront
# version of it and is not used anymore.
module "Frontend" {
  source             = "./frontend-cloudflarePages"
  cloudflare_zone_id = var.cloudflare_zone_id
  cloudflare_acc_id  = var.cloudflare_acc_id
  app_host           = local.app_host
}

module "Backend" {
  source                  = "./backend"
  aws_registry            = aws_ecr_repository.rag_registry.repository_url
  vpc_id                  = aws_vpc.rag_backend_vpc.id
  backend_subnet          = [aws_subnet.rag_vpc_backend_private_subnet.id, aws_subnet.rag_vpc_backend_private_subnet_2.id]
  worker_subnet           = [aws_subnet.rag_vpc_worker_private_subnet.id, aws_subnet.rag_vpc_worker_private_subnet_2.id]
  ai_subnet               = [aws_subnet.rag_vpc_ai_private_subnet.id, aws_subnet.rag_vpc_ai_private_subnet_2.id]
  redis_subnet            = [aws_subnet.rag_vpc_redis_private_subnet.id, aws_subnet.rag_vpc_redis_private_subnet_2.id]
  alb_sg                  = aws_security_group.alb_sg.id
  nginx_sg                = aws_security_group.nginx_sg.id
  nginx_target_grp        = aws_lb_target_group.nginx.arn
  express_backend_tg      = aws_lb_target_group.express_backend.arn
  private_route_table_ids = [aws_route_table.private_rt.id]
  task_role_arn           = var.task_role_arn
  infisical_machine_id    = var.infisical_machine_id
  infisical_project_id    = var.infisical_project_id
  ai_task_count           = var.ai_task_count
}
