#!/usr/bin/env python3
"""
End-to-end demo for the CloudWatch Bedrock Remediation Agent.

This script:
  1. (Optional) Deploys the demo Terraform resources with a deliberately
     misconfigured ASG (max_size=1 so it can't scale out).
  2. Publishes a mock CloudWatch alarm state-change event to EventBridge,
     simulating a CPU-high alarm on the demo ASG.
  3. Invokes the Bedrock agent directly and streams the response, showing
     the proposed Terraform plan.
  4. (Optional) Calls the approval URL to apply the fix.

Prerequisites:
  - AWS credentials in the environment (or ~/.aws/credentials)
  - The agent infrastructure deployed via `cd terraform && terraform apply`
  - boto3 installed (`pip install boto3`)

Usage:
  python demo.py --mode propose          # propose and notify only
  python demo.py --mode auto             # plan and auto-apply
  python demo.py --deploy-demo-infra     # also deploy demo TF resources first
  python demo.py --help
"""

import argparse
import json
import os
import subprocess
import sys
import time
import uuid

import boto3


def main():
    parser = argparse.ArgumentParser(description="CloudWatch Bedrock Agent Demo")
    parser.add_argument(
        "--mode",
        choices=["propose", "auto"],
        default="propose",
        help="Remediation mode (default: propose)",
    )
    parser.add_argument(
        "--deploy-demo-infra",
        action="store_true",
        help="Deploy demo Terraform resources (ASG + alarm) before running",
    )
    parser.add_argument(
        "--agent-id",
        default=os.environ.get("BEDROCK_AGENT_ID"),
        help="Bedrock Agent ID (or set BEDROCK_AGENT_ID env var)",
    )
    parser.add_argument(
        "--agent-alias-id",
        default=os.environ.get("BEDROCK_AGENT_ALIAS_ID"),
        help="Bedrock Agent Alias ID (or set BEDROCK_AGENT_ALIAS_ID env var)",
    )
    parser.add_argument(
        "--event-bus",
        default="default",
        help="EventBridge bus name (default: default)",
    )
    parser.add_argument(
        "--region",
        default=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
        help="AWS region",
    )
    parser.add_argument(
        "--skip-eventbridge",
        action="store_true",
        help="Skip EventBridge and invoke the Bedrock agent directly",
    )

    args = parser.parse_args()

    if not args.agent_id or not args.agent_alias_id:
        print("Error: --agent-id and --agent-alias-id are required.")
        print("       Set BEDROCK_AGENT_ID and BEDROCK_AGENT_ALIAS_ID env vars,")
        print("       or pass them as CLI arguments.")
        sys.exit(1)

    if args.deploy_demo_infra:
        deploy_demo_infrastructure()

    event = load_sample_event()

    if args.skip_eventbridge:
        print("\n=== Invoking Bedrock Agent directly ===\n")
        invoke_agent_directly(args, event)
    else:
        print("\n=== Publishing mock alarm event to EventBridge ===\n")
        publish_event(args, event)
        print("\nEvent published. The alarm_handler Lambda will invoke the agent.")
        print("Check CloudWatch Logs for the alarm_handler Lambda to see the agent response.")
        print("\nIf in 'propose' mode, you should receive an email and/or Teams notification shortly.")

        print("\n=== Alternatively, invoke the agent directly ===\n")
        invoke_agent_directly(args, event)


def deploy_demo_infrastructure():
    demo_tf_dir = os.path.join(os.path.dirname(__file__), "terraform_remediations")
    print("=== Deploying demo Terraform resources ===\n")

    for cmd in [
        ["terraform", "init", "-no-color"],
        ["terraform", "apply", "-no-color", "-auto-approve"],
    ]:
        print(f"Running: {' '.join(cmd)}")
        result = subprocess.run(cmd, cwd=demo_tf_dir)
        if result.returncode != 0:
            print(f"Terraform command failed with exit code {result.returncode}")
            sys.exit(1)

    print("\nDemo infrastructure deployed.\n")


def load_sample_event():
    event_path = os.path.join(os.path.dirname(__file__), "sample_alarm_event.json")
    with open(event_path) as f:
        return json.load(f)


def publish_event(args, event):
    events_client = boto3.client("events", region_name=args.region)

    response = events_client.put_events(
        Entries=[
            {
                "Source": event["source"],
                "DetailType": event["detail-type"],
                "Detail": json.dumps(event["detail"]),
                "EventBusName": args.event_bus,
            }
        ]
    )

    failed = response.get("FailedEntryCount", 0)
    if failed > 0:
        print(f"Warning: {failed} event(s) failed to publish")
        print(json.dumps(response["Entries"], indent=2))
    else:
        print("Event published successfully")


def invoke_agent_directly(args, event):
    """Invoke the Bedrock agent directly with the alarm context."""
    bedrock = boto3.client("bedrock-agent-runtime", region_name=args.region)
    session_id = str(uuid.uuid4())

    detail = event["detail"]
    alarm_name = detail["alarmName"]
    state = detail["state"]
    prev_state = detail["previousState"]
    config = detail["configuration"]

    prompt = (
        f"CloudWatch alarm '{alarm_name}' has transitioned from "
        f"{prev_state['value']} to {state['value']}.\n\n"
        f"Alarm reason: {state['reason']}\n"
        f"Timestamp: {state['timestamp']}\n\n"
        f"Alarm configuration:\n{json.dumps(config, indent=2)}\n\n"
        "Please investigate this alarm. Use the CloudWatch actions to gather more context, "
        "then determine if a Terraform remediation is appropriate. If so, run a Terraform plan "
        "and either propose the change (with notification) or apply it based on the configured "
        "remediation mode."
    )

    print(f"Session ID: {session_id}")
    print(f"Alarm: {alarm_name}")
    print(f"State: {prev_state['value']} → {state['value']}")
    print(f"\nSending prompt to agent...\n")

    response = bedrock.invoke_agent(
        agentId=args.agent_id,
        agentAliasId=args.agent_alias_id,
        sessionId=session_id,
        inputText=prompt,
    )

    print("=== Agent Response ===\n")
    for event in response.get("completion", []):
        if "chunk" in event:
            text = event["chunk"]["bytes"].decode("utf-8")
            print(text, end="", flush=True)
    print("\n\n=== End of Response ===")


if __name__ == "__main__":
    main()
