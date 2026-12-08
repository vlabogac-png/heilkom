project                = "heilkom"
environment            = "staging"
aws_region             = "eu-central-1"
app_domain             = "staging.praxsafe.de"
alb_certificate_arn    = ""
manage_acm_certificate = true
route53_zone_id        = "Z06479403D1XERXNVE2J8"

vpc_cidr             = "10.40.0.0/16"
public_subnet_cidrs  = ["10.40.0.0/24", "10.40.1.0/24"]
private_subnet_cidrs = ["10.40.10.0/24", "10.40.11.0/24"]

db_instance_class           = "db.t3.micro"
db_allocated_storage        = 20
rds_backup_retention_period = 1
enable_deletion_protection  = false

api_desired_count    = 1
web_desired_count    = 1
worker_desired_count = 1

api_image = "123456789012.dkr.ecr.eu-central-1.amazonaws.com/heilkom-staging/api:staging-latest"
web_image = "123456789012.dkr.ecr.eu-central-1.amazonaws.com/heilkom-staging/web:staging-latest"

heilkom_env                   = "production"
log_level                     = "INFO"
ses_from_address              = "praxis@example.com"
smtp_host                     = "email-smtp.eu-central-1.amazonaws.com"
smtp_port                     = 587
smtp_tls                      = true
smtp_username_secret_arn      = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:heilkom-staging/smtp/username-1405Sm"
smtp_password_secret_arn      = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:heilkom-staging/smtp/password-U5ZSC8"
bootstrap_password_secret_arn = "arn:aws:secretsmanager:eu-central-1:123456789012:secret:heilkom-staging/app/bootstrap-password-hSIdLm"

backup_retention_days = 14

extra_app_env = {
  HEILKOM_DEV_EXPOSE_OTP         = "false"
  HEILKOM_BOOTSTRAP_EMAIL        = "praxis@example.com"
  HEILKOM_BOOTSTRAP_TENANT_ID    = "tenantA"
  HEILKOM_BOOTSTRAP_ACTOR_ID     = "hp-demo"
  HEILKOM_BOOTSTRAP_DISPLAY_NAME = "Beispielpraxis"
  HEILKOM_BOOTSTRAP_ROLE         = "PRACTITIONER"
  HEILKOM_BOOTSTRAP_PURPOSE      = "treatment"
}
