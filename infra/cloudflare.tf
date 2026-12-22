resource "cloudflare_dns_record" "rag_api_cname" {
  zone_id = var.cloudflare_zone_id

  name    = "rag-api"
  type    = "CNAME"
  content = aws_lb.RAG_LB.dns_name
  ttl     = 1
  proxied = true
}

# Lets ACM prove we own the API hostname
resource "cloudflare_dns_record" "api_cert" {
  for_each = toset([local.api_host])

  zone_id = var.cloudflare_zone_id

  name = one([
    for dvo in aws_acm_certificate.cert.domain_validation_options :
    dvo.resource_record_name
    if dvo.domain_name == each.key
  ])

  type = one([
    for dvo in aws_acm_certificate.cert.domain_validation_options :
    dvo.resource_record_type
    if dvo.domain_name == each.key
  ])

  content = one([
    for dvo in aws_acm_certificate.cert.domain_validation_options :
    dvo.resource_record_value
    if dvo.domain_name == each.key
  ])

  ttl     = 3600
  proxied = false
}
