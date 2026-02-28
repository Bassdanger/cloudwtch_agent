"""
notify — Bedrock action group Lambda that sends remediation proposals
via email (SNS) and Microsoft Teams (Incoming Webhook Adaptive Card).
"""

import json
import logging
import os
import urllib.request
import urllib.error

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

SNS_TOPIC_ARN = os.environ["SNS_TOPIC_ARN"]
TEAMS_WEBHOOK_URL = os.environ.get("TEAMS_WEBHOOK_URL", "")

sns = boto3.client("sns")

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


@action("send_notification")
def send_notification(params):
    alarm_name = params.get("alarm_name", "Unknown Alarm")
    plan_summary = params.get("plan_summary", "No plan summary available.")
    approve_url = params.get("approve_url", "")
    reject_url = params.get("reject_url", "")
    approval_token = params.get("approval_token", "")

    results = {}

    results["email"] = _send_email(alarm_name, plan_summary, approve_url, reject_url)

    if TEAMS_WEBHOOK_URL:
        results["teams"] = _send_teams_card(alarm_name, plan_summary, approve_url, reject_url)
    else:
        results["teams"] = "Skipped (no TEAMS_WEBHOOK_URL configured)"

    return results


def _send_email(alarm_name, plan_summary, approve_url, reject_url):
    truncated_plan = plan_summary[:4000]
    subject = f"[CloudWatch Remediation] {alarm_name} — Action Required"

    body = (
        f"CloudWatch Alarm: {alarm_name}\n"
        f"{'=' * 60}\n\n"
        f"A Terraform remediation plan has been generated:\n\n"
        f"{truncated_plan}\n\n"
        f"{'=' * 60}\n\n"
    )

    if approve_url:
        body += (
            f"To APPROVE this change, open the following URL:\n{approve_url}\n\n"
            f"To REJECT this change, open the following URL:\n{reject_url}\n\n"
        )

    body += "This approval link expires in 1 hour.\n"

    sns.publish(
        TopicArn=SNS_TOPIC_ARN,
        Subject=subject[:100],
        Message=body,
    )

    return "Email sent via SNS"


def _send_teams_card(alarm_name, plan_summary, approve_url, reject_url):
    truncated_plan = plan_summary[:3000]

    card = {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.4",
                    "body": [
                        {
                            "type": "TextBlock",
                            "size": "Large",
                            "weight": "Bolder",
                            "text": f"CloudWatch Remediation: {alarm_name}",
                            "wrap": True,
                        },
                        {
                            "type": "TextBlock",
                            "text": "A Terraform remediation plan has been generated and requires your review.",
                            "wrap": True,
                        },
                        {
                            "type": "TextBlock",
                            "text": "Terraform Plan:",
                            "weight": "Bolder",
                            "spacing": "Medium",
                        },
                        {
                            "type": "TextBlock",
                            "text": truncated_plan,
                            "wrap": True,
                            "fontType": "Monospace",
                            "size": "Small",
                            "maxLines": 40,
                        },
                        {
                            "type": "TextBlock",
                            "text": "This approval link expires in 1 hour.",
                            "isSubtle": True,
                            "spacing": "Medium",
                            "wrap": True,
                        },
                    ],
                    "actions": [
                        {
                            "type": "Action.OpenUrl",
                            "title": "Approve",
                            "url": approve_url,
                            "style": "positive",
                        },
                        {
                            "type": "Action.OpenUrl",
                            "title": "Reject",
                            "url": reject_url,
                            "style": "destructive",
                        },
                    ],
                },
            }
        ],
    }

    payload = json.dumps(card).encode("utf-8")
    req = urllib.request.Request(
        TEAMS_WEBHOOK_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            logger.info("Teams webhook response: %s %s", resp.status, resp.read().decode())
            return "Teams Adaptive Card sent"
    except urllib.error.URLError as e:
        logger.error("Failed to send Teams notification: %s", e)
        return f"Teams notification failed: {e}"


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
