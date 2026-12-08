output "alb_dns_name" {
  description = "ALB DNS name"
  value       = aws_lb.app.dns_name
}

output "alb_zone_id" {
  description = "ALB hosted zone id"
  value       = aws_lb.app.zone_id
}

output "alb_certificate_arn" {
  description = "Effective ACM certificate ARN attached to ALB"
  value       = local.effective_certificate_arn
}

output "app_domain_record" {
  description = "App domain managed by Route53 (if route53_zone_id configured)"
  value       = var.route53_zone_id != "" ? var.app_domain : ""
}

output "ecs_cluster_name" {
  description = "ECS cluster name"
  value       = aws_ecs_cluster.main.name
}

output "ecs_service_api_name" {
  description = "API ECS service name"
  value       = aws_ecs_service.api.name
}

output "ecs_service_web_name" {
  description = "WEB ECS service name"
  value       = aws_ecs_service.web.name
}

output "ecs_service_worker_name" {
  description = "Worker ECS service name"
  value       = aws_ecs_service.worker.name
}

output "rds_endpoint" {
  description = "RDS endpoint"
  value       = aws_db_instance.main.address
}

output "database_url_secret_arn" {
  description = "Secret ARN containing HEILKOM_DATABASE_URL"
  value       = aws_secretsmanager_secret.database_url.arn
}

output "jwt_secret_arn" {
  description = "Secret ARN containing HEILKOM_JWT_SECRET"
  value       = aws_secretsmanager_secret.jwt_secret.arn
}

output "attachments_bucket" {
  description = "S3 bucket for app objects"
  value       = aws_s3_bucket.attachments.bucket
}

output "backups_bucket" {
  description = "S3 bucket for DB backups"
  value       = aws_s3_bucket.backups.bucket
}

output "api_ecr_repository_url" {
  description = "API ECR repository URL"
  value       = aws_ecr_repository.api.repository_url
}

output "web_ecr_repository_url" {
  description = "WEB ECR repository URL"
  value       = aws_ecr_repository.web.repository_url
}
