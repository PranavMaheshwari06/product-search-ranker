"""Kill switch for the public search function, and its automatic restore (decision D9).

Stop: SNS calls it when the budget's actual spend passes its threshold or any alarm on the topic
fires (compute per 5 minutes, compute per hour, this function's own errors and throttles);
reserved concurrency 0 throttles every call.

Restore: EventBridge calls it when a compute alarm returns to OK. It puts the configured
concurrency back only if the function is stopped, no compute alarm is in ALARM, the month's
actual spend is under the budget's stop threshold, and the last restore was over an hour ago (a
tag on the search function). Otherwise it logs why and the function stays stopped until the next
alarm change or `terraform apply`.
"""

import os
from datetime import UTC, datetime, timedelta

TAG = "psr-last-restore"  # the provider's ignore_tags keeps Terraform from removing it
MIN_GAP = timedelta(hours=1)


def handler(event, context, clients=None, now=None):
    c = clients or _clients()
    name = os.environ["TARGET_FUNCTION"]
    if event.get("source") == "aws.cloudwatch":
        return restore(c, name, now or datetime.now(UTC))
    c["lambda"].put_function_concurrency(FunctionName=name, ReservedConcurrentExecutions=0)
    print(f"kill switch: {name} reserved concurrency set to 0")
    return {"stopped": name}


def restore(c, name: str, now: datetime) -> dict:
    why = _why_not(c, name, now)
    if why:
        print(f"restore skipped: {why}")
        return {"restored": None, "skipped": why}
    want = int(os.environ["RESTORE_CONCURRENCY"])
    if want < 0:
        c["lambda"].delete_function_concurrency(FunctionName=name)
    else:
        c["lambda"].put_function_concurrency(FunctionName=name, ReservedConcurrentExecutions=want)
    # After the restore: a failed restore must not block the next try for an hour.
    c["lambda"].tag_resource(Resource=os.environ["TARGET_ARN"], Tags={TAG: now.isoformat()})
    print(f"kill switch: {name} restored (reserved concurrency {want})")
    return {"restored": name}


def _why_not(c, name: str, now: datetime) -> str | None:
    lam = c["lambda"]
    if lam.get_function_concurrency(FunctionName=name).get("ReservedConcurrentExecutions") != 0:
        return f"{name} is not stopped"
    alarms = c["cloudwatch"].describe_alarms(AlarmNames=os.environ["ALARM_NAMES"].split(","))
    firing = [a["AlarmName"] for a in alarms["MetricAlarms"] if a["StateValue"] == "ALARM"]
    if firing:
        return f"in ALARM: {', '.join(firing)}"
    budget = c["budgets"].describe_budget(
        AccountId=os.environ["TARGET_ARN"].split(":")[4], BudgetName=os.environ["BUDGET_NAME"]
    )["Budget"]
    spent = float(budget["CalculatedSpend"]["ActualSpend"]["Amount"])
    limit = float(budget["BudgetLimit"]["Amount"])
    if spent > limit * float(os.environ["BUDGET_STOP_PERCENT"]) / 100:
        return f"budget: {spent} of {limit} USD spent"
    last = lam.list_tags(Resource=os.environ["TARGET_ARN"])["Tags"].get(TAG)
    if last and now - datetime.fromisoformat(last) < MIN_GAP:
        return f"last restore {last}, less than an hour ago"
    return None


def _clients():
    import boto3

    return {n: boto3.client(n) for n in ("lambda", "cloudwatch", "budgets")}
