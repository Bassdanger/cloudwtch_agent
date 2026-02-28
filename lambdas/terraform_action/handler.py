"""
terraform_action — Bedrock action group Lambda that runs Terraform plan/apply
against the remediation source code stored in S3.

Stores pending plan metadata in DynamoDB so approval_handler can reference it.
"""

import json
import logging
import os
import shutil
import subprocess
import uuid
from datetime import datetime, timezone

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

S3_BUCKET = os.environ["TERRAFORM_SOURCE_BUCKET"]
S3_KEY = os.environ.get("TERRAFORM_SOURCE_KEY", "terraform_remediations.zip")
DYNAMODB_TABLE = os.environ["APPROVALS_TABLE"]
APPROVAL_URL_BASE = os.environ["APPROVAL_URL_BASE"]
APPROVAL_TTL = int(os.environ.get("APPROVAL_TTL_SECONDS", "3600"))
REMEDIATION_MODE = os.environ.get("REMEDIATION_MODE", "propose")
TF_BINARY = os.environ.get("TF_BINARY", "/opt/bin/terraform")

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
approvals_table = dynamodb.Table(DYNAMODB_TABLE)

FUNCTION_DISPATCH = {}


def action(name):
    def decorator(func):
        FUNCTION_DISPATCH[name] = func
        return func
    return decorator


def handler(event, context):
    logger.info("Received event: %s", json.dumps(event))

    function_name = event.get("function", "")
    parameters = _extract_parameters(event)

    if function_name not in FUNCTION_DISPATCH:
        return _error_response(event, f"Unknown function: {function_name}")

    try:
        result = FUNCTION_DISPATCH[function_name](parameters)
        return _success_response(event, result)
    except Exception as e:
        logger.exception("Error executing %s", function_name)
        return _error_response(event, str(e))


@action("terraform_plan")
def terraform_plan(params):
    work_dir = _prepare_workspace()

    _run_tf(work_dir, ["init", "-no-color", "-input=false"])

    plan_file = os.path.join(work_dir, "plan.tfplan")
    plan_output = _run_tf(work_dir, [
        "plan", "-no-color", "-input=false", f"-out={plan_file}",
    ])

    show_output = _run_tf(work_dir, ["show", "-no-color", plan_file])

    token = str(uuid.uuid4())
    ttl = int(datetime.now(timezone.utc).timestamp()) + APPROVAL_TTL
    approvals_table.put_item(Item={
        "token": token,
        "plan_output": show_output[:10000],
        "work_dir": work_dir,
        "status": "pending",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "ttl": ttl,
    })

    approve_url = f"{APPROVAL_URL_BASE}/approve?token={token}&action=approve"
    reject_url = f"{APPROVAL_URL_BASE}/approve?token={token}&action=reject"

    return {
        "plan_output": show_output,
        "approval_token": token,
        "approve_url": approve_url,
        "reject_url": reject_url,
        "remediation_mode": REMEDIATION_MODE,
    }


@action("terraform_apply")
def terraform_apply(params):
    token = params.get("approval_token")

    if token:
        item = approvals_table.get_item(Key={"token": token}).get("Item")
        if not item:
            return {"error": "Invalid or expired approval token"}
        if item["status"] != "pending":
            return {"error": f"Plan already {item['status']}"}
        work_dir = item["work_dir"]
    else:
        work_dir = _prepare_workspace()
        _run_tf(work_dir, ["init", "-no-color", "-input=false"])

    plan_file = os.path.join(work_dir, "plan.tfplan")

    if os.path.exists(plan_file):
        apply_output = _run_tf(work_dir, [
            "apply", "-no-color", "-input=false", "-auto-approve", plan_file,
        ])
    else:
        apply_output = _run_tf(work_dir, [
            "apply", "-no-color", "-input=false", "-auto-approve",
        ])

    if token:
        approvals_table.update_item(
            Key={"token": token},
            UpdateExpression="SET #s = :s, applied_at = :t",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": "applied",
                ":t": datetime.now(timezone.utc).isoformat(),
            },
        )

    return {"apply_output": apply_output}


@action("terraform_show_state")
def terraform_show_state(params):
    work_dir = _prepare_workspace()
    _run_tf(work_dir, ["init", "-no-color", "-input=false"])

    if params.get("resource_address"):
        output = _run_tf(work_dir, [
            "state", "show", "-no-color", params["resource_address"],
        ])
    else:
        output = _run_tf(work_dir, ["state", "list", "-no-color"])

    return {"state_output": output}


def _prepare_workspace():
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
        output += f"\nSTDERR:\n{result.stderr}"

    return output


def _extract_parameters(event):
    params = {}
    for param in event.get("parameters", []):
        params[param["name"]] = param["value"]
    return params


def _success_response(event, result):
    return {
        "messageVersion": "1.0",
        "response": {
            "actionGroup": event.get("actionGroup", ""),
            "function": event.get("function", ""),
            "functionResponse": {
                "responseBody": {
                    "TEXT": {
                        "body": json.dumps(result, default=str),
                    }
                }
            },
        },
    }


def _error_response(event, error_message):
    return {
        "messageVersion": "1.0",
        "response": {
            "actionGroup": event.get("actionGroup", ""),
            "function": event.get("function", ""),
            "functionResponse": {
                "responseBody": {
                    "TEXT": {
                        "body": json.dumps({"error": error_message}),
                    }
                }
            },
        },
    }
