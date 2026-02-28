variable "aws_region" {
  description = "AWS region to deploy into"
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "cloudwtch-agent"
}

variable "remediation_mode" {
  description = "Agent remediation mode: 'propose' (notify and wait for approval) or 'auto' (apply immediately)"
  type        = string
  default     = "propose"

  validation {
    condition     = contains(["propose", "auto"], var.remediation_mode)
    error_message = "remediation_mode must be 'propose' or 'auto'."
  }
}

variable "notification_email" {
  description = "Email address for SNS alarm/approval notifications"
  type        = string
}

variable "teams_webhook_url" {
  description = "Microsoft Teams Incoming Webhook URL for adaptive card notifications (optional, stored in SSM)"
  type        = string
  default     = ""
  sensitive   = true
}

variable "terraform_source_bucket" {
  description = "S3 bucket name for storing Terraform remediation source archives"
  type        = string
}

variable "approval_ttl_seconds" {
  description = "TTL in seconds for approval tokens in DynamoDB"
  type        = number
  default     = 3600
}

variable "bedrock_model_id" {
  description = "Bedrock foundation model ID for the agent"
  type        = string
  default     = "amazon.nova-pro-v1:0"
}

variable "lambda_runtime" {
  description = "Python runtime for Lambda functions"
  type        = string
  default     = "python3.12"
}

variable "lambda_timeout" {
  description = "Default Lambda timeout in seconds"
  type        = number
  default     = 120
}

variable "terraform_lambda_timeout" {
  description = "Timeout for the terraform_action Lambda (needs more time for plan/apply)"
  type        = number
  default     = 300
}
