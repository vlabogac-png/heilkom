variable "project" {
  description = "Project slug used for resource names"
  type        = string
  default     = "heilkom"
}

variable "environment" {
  description = "Deployment environment (staging|prod)"
  type        = string
}

variable "aws_region" {
  description = "AWS region"
  type        = string
  default     = "eu-central-1"
}

variable "vpc_cidr" {
  description = "CIDR block for VPC"
  type        = string
  default     = "10.40.0.0/16"
}

variable "public_subnet_cidrs" {
  description = "Public subnet CIDRs (min 2 AZs)"
  type        = list(string)
  default     = ["10.40.0.0/24", "10.40.1.0/24"]
}

variable "private_subnet_cidrs" {
  description = "Private subnet CIDRs (min 2 AZs)"
  type        = list(string)
  default     = ["10.40.10.0/24", "10.40.11.0/24"]
}

variable "db_instance_class" {
  description = "RDS instance class"
  type        = string
  default     = "db.t4g.medium"
}

variable "db_allocated_storage" {
  description = "RDS allocated storage in GB"
  type        = number
  default     = 100
}

variable "rds_backup_retention_period" {
  description = "RDS automated backup retention period in days"
  type        = number
  default     = 7
}

variable "db_name" {
  description = "Initial database name"
  type        = string
  default     = "heilkom"
}

variable "db_username" {
  description = "Database admin username"
  type        = string
  default     = "heilkom"
}

variable "alb_certificate_arn" {
  description = "ACM certificate ARN for app domain"
  type        = string
  default     = ""
}

variable "app_domain" {
  description = "Public app domain, e.g. app.heilkom.example"
  type        = string
}

variable "manage_acm_certificate" {
  description = "When true, terraform provisions ACM + DNS validation via Route53 for app_domain"
  type        = bool
  default     = false
}

variable "route53_zone_id" {
  description = "Route53 hosted zone id for app_domain (optional)"
  type        = string
  default     = ""
}

variable "api_desired_count" {
  description = "Desired ECS task count for API"
  type        = number
  default     = 2
}

variable "web_desired_count" {
  description = "Desired ECS task count for WEB"
  type        = number
  default     = 2
}

variable "worker_desired_count" {
  description = "Desired ECS task count for worker"
  type        = number
  default     = 1
}

variable "api_cpu" {
  description = "API task CPU units"
  type        = number
  default     = 512
}

variable "api_memory" {
  description = "API task memory in MiB"
  type        = number
  default     = 1024
}

variable "web_cpu" {
  description = "Web task CPU units"
  type        = number
  default     = 256
}

variable "web_memory" {
  description = "Web task memory in MiB"
  type        = number
  default     = 512
}

variable "worker_cpu" {
  description = "Worker task CPU units"
  type        = number
  default     = 256
}

variable "worker_memory" {
  description = "Worker task memory in MiB"
  type        = number
  default     = 512
}

variable "api_image" {
  description = "API image URI (should usually point to :staging-latest or :prod-latest)"
  type        = string
}

variable "web_image" {
  description = "Web image URI (should usually point to :staging-latest or :prod-latest)"
  type        = string
}

variable "ses_from_address" {
  description = "Default sender mail address for invitations/OTP"
  type        = string
  default     = "no-reply@heilkom.example"
}

variable "smtp_host" {
  description = "SMTP host used by API (SES SMTP endpoint in prod)"
  type        = string
  default     = "email-smtp.eu-central-1.amazonaws.com"
}

variable "smtp_port" {
  description = "SMTP port used by API"
  type        = number
  default     = 587
}

variable "smtp_tls" {
  description = "Enable STARTTLS for SMTP"
  type        = bool
  default     = true
}

variable "smtp_username_secret_arn" {
  description = "Secrets Manager ARN containing SMTP username (optional)"
  type        = string
  default     = ""
}

variable "smtp_password_secret_arn" {
  description = "Secrets Manager ARN containing SMTP password (optional)"
  type        = string
  default     = ""
}

variable "bootstrap_password_secret_arn" {
  description = "Secrets Manager ARN containing HEILKOM_BOOTSTRAP_PASSWORD (optional)"
  type        = string
  default     = ""
}

variable "heilkom_env" {
  description = "Application env flag"
  type        = string
  default     = "production"
}

variable "log_level" {
  description = "Application log level"
  type        = string
  default     = "INFO"
}

variable "extra_app_env" {
  description = "Additional app env vars"
  type        = map(string)
  default     = {}
}

variable "backup_retention_days" {
  description = "S3 object retention in days"
  type        = number
  default     = 30
}

variable "enable_deletion_protection" {
  description = "Enable deletion protection for RDS"
  type        = bool
  default     = true
}
