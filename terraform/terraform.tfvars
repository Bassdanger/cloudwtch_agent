# ──────────────────────────────────────────────────────────────
# Required
# ──────────────────────────────────────────────────────────────

notification_email      = "cloudwithcallahan@gmail.com"
terraform_source_bucket = "callamans-cloudwtch-tf-source"

# ──────────────────────────────────────────────────────────────
# Optional — uncomment and adjust as needed
# ──────────────────────────────────────────────────────────────

# aws_region       = "us-east-1"
# project_name     = "cloudwtch-agent"
# remediation_mode = "propose"            # "propose" or "auto"

# Microsoft Teams Incoming Webhook URL (leave blank to skip Teams notifications)
# teams_webhook_url = "https://outlook.office.com/webhook/..."

# How long approval links stay valid (seconds)
# approval_ttl_seconds = 3600

# Bedrock model — Amazon Nova Pro requires no third-party access approval
bedrock_model_id = "amazon.nova-pro-v1:0"

# Lambda settings
# lambda_runtime           = "python3.12"
# lambda_timeout           = 120
# terraform_lambda_timeout = 300
