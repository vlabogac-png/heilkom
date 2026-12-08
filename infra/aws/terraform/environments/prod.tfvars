project                = "heilkom"
environment            = "prod"
aws_region             = "eu-central-1"
app_domain             = "app.praxsafe.de"
alb_certificate_arn    = ""
manage_acm_certificate = true
route53_zone_id        = "Z06479403D1XERXNVE2J8"

vpc_cidr             = "10.41.0.0/16"
public_subnet_cidrs  = ["10.41.0.0/24", "10.41.1.0/24"]
private_subnet_cidrs = ["10.41.10.0/24", "10.41.11.0/24"]

db_instance_class          = "db.t4g.large"
db_allocated_storage       = 200
enable_deletion_protection = true

api_desired_count    = 2
web_desired_count    = 2
worker_desired_count = 1

api_image = "123456789012.dkr.ecr.eu-central-1.amazonaws.com/heilkom-prod/api:prod-latest"
web_image = "123456789012.dkr.ecr.eu-central-1.amazonaws.com/heilkom-prod/web:prod-latest"

heilkom_env              = "production"
log_level                = "INFO"
ses_from_address         = "no-reply@praxsafe.de"
smtp_host                = "email-smtp.eu-central-1.amazonaws.com"
smtp_port                = 587
smtp_tls                 = true
smtp_username_secret_arn = "arn:aws:secretsmanager:eu-central-1:977099029426:secret:heilkom-prod/smtp/username-mtEfvC"
smtp_password_secret_arn = "arn:aws:secretsmanager:eu-central-1:977099029426:secret:heilkom-prod/smtp/password-flaFia"

backup_retention_days = 30

extra_app_env = {
  HEILKOM_DEV_EXPOSE_OTP = "false"
}
