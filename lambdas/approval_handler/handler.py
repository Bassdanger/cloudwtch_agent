"""
approval_handler — API Gateway webhook that validates an approval token
from DynamoDB, then triggers terraform apply or records a rejection.
"""

import json
import logging
import os
import subprocess
import shutil
from datetime import datetime, timezone

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

DYNAMODB_TABLE = os.environ["APPROVALS_TABLE"]
S3_BUCKET = os.environ["TERRAFORM_SOURCE_BUCKET"]
S3_KEY = os.environ.get("TERRAFORM_SOURCE_KEY", "terraform_remediations.zip")
TF_BINARY = os.environ.get("TF_BINARY", "/opt/bin/terraform")

dynamodb = boto3.resource("dynamodb")
approvals_table = dynamodb.Table(DYNAMODB_TABLE)
s3 = boto3.client("s3")


def handler(event, context):
    logger.info("Received event: %s", json.dumps(event))

    query_params = event.get("queryStringParameters") or {}
    token = query_params.get("token")
    action = query_params.get("action", "approve")

    if not token:
        return _html_response(400, "Missing Token", "No approval token provided.")

    item = approvals_table.get_item(Key={"token": token}).get("Item")

    if not item:
        return _html_response(404, "Invalid Token", "This approval token is invalid or has expired.")

    if item["status"] != "pending":
        return _html_response(
            409,
            "Already Processed",
            f"This remediation was already <strong>{item['status']}</strong>.",
        )

    now = datetime.now(timezone.utc)
    ttl = item.get("ttl", 0)
    if ttl and now.timestamp() > ttl:
        approvals_table.update_item(
            Key={"token": token},
            UpdateExpression="SET #s = :s",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":s": "expired"},
        )
        return _html_response(410, "Expired", "This approval link has expired.")

    if action == "reject":
        approvals_table.update_item(
            Key={"token": token},
            UpdateExpression="SET #s = :s, rejected_at = :t",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": "rejected",
                ":t": now.isoformat(),
            },
        )
        return _html_response(200, "Rejected", "The remediation has been rejected. No changes were applied.")

    try:
        apply_output = _run_terraform_apply(item)

        approvals_table.update_item(
            Key={"token": token},
            UpdateExpression="SET #s = :s, applied_at = :t, apply_output = :o",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": "applied",
                ":t": now.isoformat(),
                ":o": apply_output[:10000],
            },
        )

        return _html_response(
            200,
            "Applied Successfully",
            f"The Terraform remediation has been applied.\n\n<pre>{_escape_html(apply_output[:5000])}</pre>",
        )

    except Exception as e:
        logger.exception("Failed to apply Terraform")
        approvals_table.update_item(
            Key={"token": token},
            UpdateExpression="SET #s = :s, error = :e",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": "failed",
                ":e": str(e)[:5000],
            },
        )
        return _html_response(500, "Apply Failed", f"Terraform apply failed: {_escape_html(str(e))}")


def _run_terraform_apply(item):
    work_dir = item.get("work_dir")

    if not work_dir or not os.path.exists(work_dir):
        work_dir = _prepare_workspace()

    plan_file = os.path.join(work_dir, "plan.tfplan")

    if not os.path.exists(os.path.join(work_dir, ".terraform")):
        _run_tf(work_dir, ["init", "-no-color", "-input=false"])

    if os.path.exists(plan_file):
        return _run_tf(work_dir, ["apply", "-no-color", "-input=false", "-auto-approve", plan_file])
    else:
        return _run_tf(work_dir, ["apply", "-no-color", "-input=false", "-auto-approve"])


def _prepare_workspace():
    import uuid
    work_dir = f"/tmp/tf-{uuid.uuid4().hex[:8]}"
    os.makedirs(work_dir, exist_ok=True)

    zip_path = os.path.join(work_dir, "source.zip")
    s3.download_file(S3_BUCKET, S3_KEY, zip_path)
    shutil.unpack_archive(zip_path, work_dir)
    os.remove(zip_path)

    return work_dir


def _run_tf(work_dir, args):
    cmd = [TF_BINARY] + args
    logger.info("Running: %s in %s", " ".join(cmd), work_dir)

    result = subprocess.run(
        cmd,
        cwd=work_dir,
        capture_output=True,
        text=True,
        timeout=240,
        env={**os.environ, "TF_IN_AUTOMATION": "1"},
    )

    output = result.stdout
    if result.returncode != 0:
        logger.error("Terraform stderr: %s", result.stderr)
        raise RuntimeError(f"Terraform exited with code {result.returncode}: {result.stderr[:2000]}")

    return output


def _escape_html(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _html_response(status_code, title, body):
    html = (
        "<!DOCTYPE html>"
        "<html><head><meta charset='utf-8'>"
        f"<title>{title}</title>"
        "<style>"
        "body { font-family: -apple-system, sans-serif; max-width: 700px; margin: 50px auto; padding: 20px; }"
        "h1 { color: #232f3e; } pre { background: #f4f4f4; padding: 15px; overflow-x: auto; border-radius: 6px; }"
        ".success { color: #1a7f37; } .error { color: #cf222e; } .warn { color: #9a6700; }"
        "</style></head><body>"
        f"<h1>{title}</h1>"
        f"<div>{body}</div>"
        "</body></html>"
    )
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "text/html"},
        "body": html,
    }
