"""
cloudwatch_action — Bedrock action group Lambda that provides CloudWatch
read operations: describe alarms, get metric statistics, describe alarm history.
"""

import json
import logging
from datetime import datetime, timedelta, timezone

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

cloudwatch = boto3.client("cloudwatch")

FUNCTION_DISPATCH = {}


def action(name):
    """Decorator to register a function as a Bedrock action group handler."""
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


@action("describe_alarms")
def describe_alarms(params):
    kwargs = {}
    if params.get("alarm_names"):
        kwargs["AlarmNames"] = params["alarm_names"].split(",")
    if params.get("state_value"):
        kwargs["StateValue"] = params["state_value"]
    if params.get("alarm_name_prefix"):
        kwargs["AlarmNamePrefix"] = params["alarm_name_prefix"]

    kwargs["MaxRecords"] = int(params.get("max_records", 10))

    response = cloudwatch.describe_alarms(**kwargs)
    alarms = response.get("MetricAlarms", []) + response.get("CompositeAlarms", [])

    return [_serialize_alarm(a) for a in alarms]


@action("get_metric_statistics")
def get_metric_statistics(params):
    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(hours=int(params.get("hours_back", 1)))
    period = int(params.get("period", 300))

    kwargs = {
        "Namespace": params["namespace"],
        "MetricName": params["metric_name"],
        "StartTime": start_time,
        "EndTime": end_time,
        "Period": period,
        "Statistics": params.get("statistics", "Average").split(","),
    }

    if params.get("dimensions"):
        kwargs["Dimensions"] = json.loads(params["dimensions"])

    response = cloudwatch.get_metric_statistics(**kwargs)
    datapoints = sorted(response.get("Datapoints", []), key=lambda d: d["Timestamp"])

    return [
        {
            "timestamp": dp["Timestamp"].isoformat(),
            **{k: dp[k] for k in ["Average", "Sum", "Minimum", "Maximum", "SampleCount"] if k in dp},
        }
        for dp in datapoints
    ]


@action("describe_alarm_history")
def describe_alarm_history(params):
    kwargs = {
        "AlarmName": params["alarm_name"],
        "HistoryItemType": params.get("history_item_type", "StateUpdate"),
        "MaxRecords": int(params.get("max_records", 10)),
    }

    end_date = datetime.now(timezone.utc)
    start_date = end_date - timedelta(hours=int(params.get("hours_back", 24)))
    kwargs["StartDate"] = start_date
    kwargs["EndDate"] = end_date

    response = cloudwatch.describe_alarm_history(**kwargs)

    return [
        {
            "timestamp": item["Timestamp"].isoformat(),
            "type": item["HistoryItemType"],
            "summary": item["HistorySummary"],
        }
        for item in response.get("AlarmHistoryItems", [])
    ]


@action("list_alarms_in_alarm_state")
def list_alarms_in_alarm_state(params):
    response = cloudwatch.describe_alarms(StateValue="ALARM", MaxRecords=50)
    alarms = response.get("MetricAlarms", []) + response.get("CompositeAlarms", [])
    return [_serialize_alarm(a) for a in alarms]


def _serialize_alarm(alarm):
    return {
        "alarm_name": alarm.get("AlarmName"),
        "alarm_arn": alarm.get("AlarmArn"),
        "state_value": alarm.get("StateValue"),
        "state_reason": alarm.get("StateReason"),
        "metric_name": alarm.get("MetricName"),
        "namespace": alarm.get("Namespace"),
        "dimensions": alarm.get("Dimensions", []),
        "threshold": alarm.get("Threshold"),
        "comparison_operator": alarm.get("ComparisonOperator"),
        "evaluation_periods": alarm.get("EvaluationPeriods"),
        "period": alarm.get("Period"),
        "statistic": alarm.get("Statistic"),
    }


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
