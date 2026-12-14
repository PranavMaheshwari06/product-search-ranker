"""Kill switch for the public search function: reserved concurrency 0 throttles every call.

SNS calls it when the budget's actual spend passes its threshold or any alarm on the topic fires:
compute per 5 minutes, compute per hour, and this function's own errors and throttles.
`terraform apply` restores the configured concurrency.
"""

import os


def handler(event, context, client=None):
    if client is None:
        import boto3

        client = boto3.client("lambda")
    name = os.environ["TARGET_FUNCTION"]
    client.put_function_concurrency(FunctionName=name, ReservedConcurrentExecutions=0)
    print(f"kill switch: {name} reserved concurrency set to 0")
    return {"stopped": name}
