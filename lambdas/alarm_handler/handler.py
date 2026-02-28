"""
alarm_handler — Receives EventBridge CloudWatch alarm state-change events
and invokes the Bedrock remediation agent with alarm context.
"""

import json
import logging
import os
import uuid

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

AGENT_ID = os.environ["BEDROCK_AGENT_ID"]
AGENT_ALIAS_ID = os.environ["BEDROCK_AGENT_ALIAS_ID"]

bedrock_runtime = boto3.client("bedrock-agent-runtime")


def handler(event, context):
    logger.info("Received event: %s", json.dumps(event))

    alarm_name = event.get("detail", {}).get("alarmName", "unknown")
    alarm_state = event.get("detail", {}).get("state", {})
    previous_state = event.get("detail", {}).get("previousState", {})
    alarm_config = event.get("detail", {}).get("configuration", {})

    prompt = _build_prompt(alarm_name, alarm_state, previous_state, alarm_config)
    session_id = str(uuid.uuid4())

    logger.info("Invoking Bedrock agent for alarm '%s', session %s", alarm_name, session_id)

    response = bedrock_runtime.invoke_agent(
        agentId=AGENT_ID,
        agentAliasId=AGENT_ALIAS_ID,
        sessionId=session_id,
        inputText=prompt,
    )

    completion = _collect_response(response)
    logger.info("Agent response: %s", completion)

    return {
        "statusCode": 200,
        "body": json.dumps({
            "alarm_name": alarm_name,
            "session_id": session_id,
            "agent_response": completion,
        }),
    }


def _build_prompt(alarm_name, alarm_state, previous_state, alarm_config):
    return (
        f"CloudWatch alarm '{alarm_name}' has transitioned from "
        f"{previous_state.get('value', 'UNKNOWN')} to {alarm_state.get('value', 'UNKNOWN')}.\n\n"
        f"Alarm reason: {alarm_state.get('reason', 'N/A')}\n"
        f"Timestamp: {alarm_state.get('timestamp', 'N/A')}\n\n"
        f"Alarm configuration:\n{json.dumps(alarm_config, indent=2)}\n\n"
        "Please investigate this alarm. Use the CloudWatch actions to gather more context, "
        "then determine if a Terraform remediation is appropriate. If so, run a Terraform plan "
        "and either propose the change (with notification) or apply it based on the configured "
        "remediation mode."
    )


def _collect_response(response):
    chunks = []
    for event in response.get("completion", []):
        if "chunk" in event:
            chunks.append(event["chunk"]["bytes"].decode("utf-8"))
    return "".join(chunks)
