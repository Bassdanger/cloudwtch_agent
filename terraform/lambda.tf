# -----------------------------------------------------------------------------
# Terraform binary Lambda Layer
# -----------------------------------------------------------------------------

resource "aws_lambda_layer_version" "terraform" {
  layer_name          = "${var.project_name}-terraform"
  filename            = "${path.module}/../build/terraform_layer.zip"
  compatible_runtimes = [var.lambda_runtime]
  description         = "Terraform binary for remediation execution"
}

# -----------------------------------------------------------------------------
# alarm_handler
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "alarm_handler" {
  function_name = "${var.project_name}-alarm-handler"
  role          = aws_iam_role.alarm_handler.arn
  handler       = "handler.handler"
  runtime       = var.lambda_runtime
  timeout       = var.lambda_timeout
  memory_size   = 256
  filename      = "${path.module}/../build/alarm_handler.zip"

  environment {
    variables = {
      BEDROCK_AGENT_ID       = aws_bedrockagent_agent.remediation_agent.agent_id
      BEDROCK_AGENT_ALIAS_ID = aws_bedrockagent_agent_alias.live.agent_alias_id
    }
  }
}

# -----------------------------------------------------------------------------
# cloudwatch_action
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "cloudwatch_action" {
  function_name = "${var.project_name}-cw-action"
  role          = aws_iam_role.cloudwatch_action.arn
  handler       = "handler.handler"
  runtime       = var.lambda_runtime
  timeout       = var.lambda_timeout
  memory_size   = 256
  filename      = "${path.module}/../build/cloudwatch_action.zip"
}

# -----------------------------------------------------------------------------
# terraform_action
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "terraform_action" {
  function_name = "${var.project_name}-tf-action"
  role          = aws_iam_role.terraform_action.arn
  handler       = "handler.handler"
  runtime       = var.lambda_runtime
  timeout       = var.terraform_lambda_timeout
  memory_size   = 512
  filename      = "${path.module}/../build/terraform_action.zip"

  layers = [aws_lambda_layer_version.terraform.arn]

  environment {
    variables = {
      TERRAFORM_SOURCE_BUCKET = aws_s3_bucket.terraform_source.bucket
      TERRAFORM_SOURCE_KEY    = "terraform_remediations.zip"
      APPROVALS_TABLE         = aws_dynamodb_table.approvals.name
      APPROVAL_URL_BASE       = aws_apigatewayv2_stage.default.invoke_url
      APPROVAL_TTL_SECONDS    = tostring(var.approval_ttl_seconds)
      REMEDIATION_MODE        = var.remediation_mode
      TF_BINARY               = "/opt/bin/terraform"
    }
  }
}

# -----------------------------------------------------------------------------
# notify
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "notify" {
  function_name = "${var.project_name}-notify"
  role          = aws_iam_role.notify.arn
  handler       = "handler.handler"
  runtime       = var.lambda_runtime
  timeout       = var.lambda_timeout
  memory_size   = 256
  filename      = "${path.module}/../build/notify.zip"

  environment {
    variables = {
      SNS_TOPIC_ARN    = aws_sns_topic.notifications.arn
      TEAMS_WEBHOOK_URL = var.teams_webhook_url != "" ? var.teams_webhook_url : aws_ssm_parameter.teams_webhook_url.value
    }
  }
}

resource "aws_ssm_parameter" "teams_webhook_url" {
  name        = "/${var.project_name}/teams-webhook-url"
  description = "Microsoft Teams Incoming Webhook URL"
  type        = "SecureString"
  value       = var.teams_webhook_url != "" ? var.teams_webhook_url : "placeholder"

  lifecycle {
    ignore_changes = [value]
  }
}

# -----------------------------------------------------------------------------
# approval_handler
# -----------------------------------------------------------------------------

resource "aws_lambda_function" "approval_handler" {
  function_name = "${var.project_name}-approval-handler"
  role          = aws_iam_role.approval_handler.arn
  handler       = "handler.handler"
  runtime       = var.lambda_runtime
  timeout       = var.terraform_lambda_timeout
  memory_size   = 512
  filename      = "${path.module}/../build/approval_handler.zip"

  layers = [aws_lambda_layer_version.terraform.arn]

  environment {
    variables = {
      APPROVALS_TABLE         = aws_dynamodb_table.approvals.name
      TERRAFORM_SOURCE_BUCKET = aws_s3_bucket.terraform_source.bucket
      TERRAFORM_SOURCE_KEY    = "terraform_remediations.zip"
      TF_BINARY               = "/opt/bin/terraform"
    }
  }
}

# -----------------------------------------------------------------------------
# SNS Topic for email notifications
# -----------------------------------------------------------------------------

resource "aws_sns_topic" "notifications" {
  name = "${var.project_name}-notifications"
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.notifications.arn
  protocol  = "email"
  endpoint  = var.notification_email
}

# -----------------------------------------------------------------------------
# Lambda permissions for Bedrock Agent to invoke action group Lambdas
# -----------------------------------------------------------------------------

resource "aws_lambda_permission" "bedrock_invoke_cw_action" {
  statement_id  = "AllowBedrockInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.cloudwatch_action.function_name
  principal     = "bedrock.amazonaws.com"
  source_arn    = aws_bedrockagent_agent.remediation_agent.agent_arn
}

resource "aws_lambda_permission" "bedrock_invoke_tf_action" {
  statement_id  = "AllowBedrockInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.terraform_action.function_name
  principal     = "bedrock.amazonaws.com"
  source_arn    = aws_bedrockagent_agent.remediation_agent.agent_arn
}

resource "aws_lambda_permission" "bedrock_invoke_notify" {
  statement_id  = "AllowBedrockInvoke"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.notify.function_name
  principal     = "bedrock.amazonaws.com"
  source_arn    = aws_bedrockagent_agent.remediation_agent.agent_arn
}
