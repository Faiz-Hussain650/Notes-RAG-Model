output "alb_dns_name" {
  description = "AWS ALB DNS name"
  value       = aws_lb.RAG_LB.dns_name
}

output "alb_zone_id" {
  description = "AWS ALB hosted zone ID"
  value       = aws_lb.RAG_LB.zone_id
}

output "pages_domain_url" {
  description = "Public pages hostname"
  value       = "https://${local.app_host}"
}

output "api_url" {
  description = "Public API hostname"
  value       = "https://${local.api_host}"
}

output "alb_arn" {
  value = aws_lb.RAG_LB.arn
}

output "target_group_arn" {
  value = aws_lb_target_group.nginx.arn
}

output "mtls_trust_store_arn" {
  value = aws_lb_trust_store.cloudflare.arn
}
