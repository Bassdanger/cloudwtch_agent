resource "aws_bedrockagent_agent" "remediation_agent" {
  agent_name              = "${var.project_name}-agent"
  agent_resource_role_arn = aws_iam_role.bedrock_agent.arn
  foundation_model        = var.bedrock_model_id
  description             = "CloudWatch alarm remediation agent that proposes or applies Terraform changes"
  idle_session_ttl_in_seconds = 600

  instruction = file("${path.module}/../agent/instructions.md")
}

resource "aws_bedrockagent_agent_action_group" "cloudwatch_actions" {
  action_group_name          = "CloudWatchActions"
  agent_id                   = aws_bedrockagent_agent.remediation_agent.agent_id
  agent_version              = "DRAFT"
  description                = "Read-only CloudWatch operations for gathering alarm and metric context"
  skip_resource_in_use_check = true

  action_group_executor {
    lambda = aws_lambda_function.cloudwatch_action.arn
  }

  api_schema {
    payload = file("${path.module}/../agent/schemas/cloudwatch_schema.json")
  }
}

resource "aws_bedrockagent_agent_action_group" "terraform_actions" {
  action_group_name          = "TerraformActions"
  agent_id                   = aws_bedrockagent_agent.remediation_agent.agent_id
  agent_version              = "DRAFT"
  description                = "Terraform operations for planning and applying infrastructure remediations"
  skip_resource_in_use_check = true

  action_group_executor {
    lambda = aws_lambda_function.terraform_action.arn
  }

  api_schema {
    payload = file("${path.module}/../agent/schemas/terraform_schema.json")
  }
}

resource "aws_bedrockagent_agent_action_group" "notify_actions" {
  action_group_name          = "NotificationActions"
  agent_id                   = aws_bedrockagent_agent.remediation_agent.agent_id
  agent_version              = "DRAFT"
  description                = "Send remediation proposal notifications via email and Microsoft Teams"
  skip_resource_in_use_check = true

  action_group_executor {
    lambda = aws_lambda_function.notify.arn
  }

  api_schema {
    payload = file("${path.module}/../agent/schemas/notify_schema.json")
  }
}

resource "aws_bedrockagent_agent_alias" "live" {
  agent_id         = aws_bedrockagent_agent.remediation_agent.agent_id
  agent_alias_name = "live"
  description      = "Live alias for the remediation agent"
}
