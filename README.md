# CloudWatch Bedrock Remediation Agent

An AWS Bedrock agent that monitors CloudWatch alarms via EventBridge and proposes
or automatically applies Terraform changes to remediate infrastructure issues.

## Architecture

1. **EventBridge** captures CloudWatch alarm state changes and invokes the `alarm_handler` Lambda.
2. **alarm_handler** invokes a **Bedrock Agent** (Claude 3.5 Sonnet) with alarm context.
3. The agent uses two action groups:
   - **CloudWatchActions** — reads alarm details, metric history, and alarm history.
   - **TerraformActions** — runs `terraform plan` / `terraform apply` against your infrastructure code.
4. In **propose** mode the agent calls the **notify** Lambda, which sends:
   - An **email** via SNS with the plan summary and an approval link.
   - A **Microsoft Teams Adaptive Card** with Approve / Reject buttons.
5. Clicking **Approve** hits API Gateway → **approval_handler** → validates a DynamoDB token → triggers `terraform apply`.
6. In **auto** mode the agent applies the plan immediately.

## Repository Structure

```
terraform/          Infrastructure-as-code for the agent itself
lambdas/            Lambda function source code
  alarm_handler/    EventBridge → Bedrock agent invocation
  cloudwatch_action/  Bedrock action group: CloudWatch APIs
  terraform_action/   Bedrock action group: Terraform plan/apply
  notify/             Email + Teams notification
  approval_handler/   Approval webhook handler
agent/              Bedrock agent prompt and OpenAPI schemas
terraform_remediations/  Your infrastructure Terraform (agent targets this)
scripts/            Build & packaging helpers
demo/               End-to-end demo runner
```

## Prerequisites

- AWS CLI configured with appropriate credentials
- Terraform >= 1.5
- Python 3.12
- An S3 bucket for Terraform state (configure in `terraform/main.tf`)

## Deployment

1. **Package Lambdas and Terraform layer:**

   ```bash
   ./scripts/package_lambdas.sh
   ```

2. **Deploy infrastructure:**

   ```bash
   cd terraform
   terraform init
   terraform plan
   terraform apply
   ```

3. **Configure notifications:**
   - Confirm the SNS email subscription (check your inbox).
   - Set `teams_webhook_url` in your Terraform variables or SSM Parameter Store.

## Configuration

| Variable | Description | Default |
|---|---|---|
| `aws_region` | AWS region | `us-east-1` |
| `remediation_mode` | `propose` or `auto` | `propose` |
| `notification_email` | Email for SNS subscription | (required) |
| `teams_webhook_url` | Microsoft Teams Incoming Webhook URL | `""` |
| `terraform_source_bucket` | S3 bucket for TF source archive | (required) |
| `approval_ttl_seconds` | How long approval tokens are valid | `3600` |

## Running the Demo

```bash
cd demo
python demo.py --mode propose
```

See `demo/README` section in `demo.py` for details.

## License

MIT
