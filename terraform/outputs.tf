output "bedrock_agent_id" {
  description = "Bedrock Agent ID"
  value       = aws_bedrockagent_agent.remediation_agent.agent_id
}

output "bedrock_agent_alias_id" {
  description = "Bedrock Agent Alias ID"
  value       = aws_bedrockagent_agent_alias.live.agent_alias_id
}

output "api_gateway_url" {
  description = "API Gateway base URL for approval webhooks"
  value       = aws_apigatewayv2_stage.default.invoke_url
}

output "approval_url_template" {
  description = "Template URL for approvals (replace TOKEN)"
  value       = "${aws_apigatewayv2_stage.default.invoke_url}/approve?token=TOKEN&action=approve"
}

output "sns_topic_arn" {
  description = "SNS Topic ARN for email notifications"
  value       = aws_sns_topic.notifications.arn
}

output "terraform_source_bucket" {
  description = "S3 bucket for Terraform source archives"
  value       = aws_s3_bucket.terraform_source.bucket
}

output "eventbridge_rule_arn" {
  description = "EventBridge rule ARN for CloudWatch alarm state changes"
  value       = aws_cloudwatch_event_rule.alarm_state_change.arn
}
