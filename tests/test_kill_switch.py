import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1] / "deploy" / "terraform" / "aws" / "kill_switch.py"
ARN = "arn:aws:lambda:eu-central-1:000000000000:function:psr"
NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
ALARM_EVENT = {
    "source": "aws.cloudwatch",
    "detail-type": "CloudWatch Alarm State Change",
    "detail": {"alarmName": "psr-compute-per-5min", "state": {"value": "OK"}},
}


class FakeLambda:
    def __init__(self, reserved=0, tags=None):
        self.calls, self.reserved, self.tags = [], reserved, dict(tags or {})

    def put_function_concurrency(self, **kw):
        self.calls.append(("put", kw))

    def delete_function_concurrency(self, **kw):
        self.calls.append(("delete", kw))

    def get_function_concurrency(self, **kw):
        return {} if self.reserved is None else {"ReservedConcurrentExecutions": self.reserved}

    def list_tags(self, Resource):
        return {"Tags": self.tags}

    def tag_resource(self, Resource, Tags):
        self.calls.append(("tag", Tags))


class FakeCloudWatch:
    def __init__(self, states):
        self.states = states

    def describe_alarms(self, AlarmNames):
        return {
            "MetricAlarms": [
                {"AlarmName": n, "StateValue": self.states.get(n, "OK")} for n in AlarmNames
            ]
        }


class FakeBudgets:
    def __init__(self, spent, limit=10.0):
        self.spent, self.limit = spent, limit

    def describe_budget(self, AccountId, BudgetName):
        assert AccountId == "000000000000" and BudgetName == "psr-monthly"
        return {
            "Budget": {
                "BudgetLimit": {"Amount": str(self.limit), "Unit": "USD"},
                "CalculatedSpend": {"ActualSpend": {"Amount": str(self.spent), "Unit": "USD"}},
            }
        }


@pytest.fixture
def mod(monkeypatch):
    spec = importlib.util.spec_from_file_location("kill_switch", PATH)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for k, v in {
        "TARGET_FUNCTION": "psr",
        "TARGET_ARN": ARN,
        "RESTORE_CONCURRENCY": "-1",
        "ALARM_NAMES": "psr-compute-per-hour,psr-compute-per-5min",
        "BUDGET_NAME": "psr-monthly",
        "BUDGET_STOP_PERCENT": "80",
    }.items():
        monkeypatch.setenv(k, v)
    return m


def clients(lam=None, alarms=None, spent=0.0):
    return {
        "lambda": lam or FakeLambda(),
        "cloudwatch": FakeCloudWatch(alarms or {}),
        "budgets": FakeBudgets(spent),
    }


def test_kill_switch_sets_concurrency_to_zero(mod):
    c = clients()
    assert mod.handler({"Records": []}, None, clients=c, now=NOW) == {"stopped": "psr"}
    stop = {"FunctionName": "psr", "ReservedConcurrentExecutions": 0}
    assert c["lambda"].calls == [("put", stop)]


def test_restore_removes_the_reservation_and_records_the_time(mod):
    c = clients()
    assert mod.handler(ALARM_EVENT, None, clients=c, now=NOW) == {"restored": "psr"}
    assert c["lambda"].calls == [
        ("delete", {"FunctionName": "psr"}),
        ("tag", {mod.TAG: NOW.isoformat()}),
    ]


def test_restore_puts_back_a_configured_reservation(mod, monkeypatch):
    monkeypatch.setenv("RESTORE_CONCURRENCY", "2")
    c = clients()
    mod.handler(ALARM_EVENT, None, clients=c, now=NOW)
    assert c["lambda"].calls[0] == (
        "put",
        {"FunctionName": "psr", "ReservedConcurrentExecutions": 2},
    )


@pytest.mark.parametrize(
    "lam, alarms, spent, why",
    [
        (FakeLambda(), {}, 8.01, "budget"),  # over 80 % of 10 USD: the budget stop stands
        (FakeLambda(), {"psr-compute-per-hour": "ALARM"}, 0.0, "ALARM"),
        (
            FakeLambda(tags={"psr-last-restore": (NOW - timedelta(minutes=59)).isoformat()}),
            {},
            0.0,
            "less than an hour",
        ),  # fmt: skip
        (FakeLambda(reserved=None), {}, 0.0, "not stopped"),
        (FakeLambda(reserved=2), {}, 0.0, "not stopped"),
    ],
)
def test_restore_is_skipped(mod, lam, alarms, spent, why):
    c = clients(lam, alarms, spent)
    out = mod.handler(ALARM_EVENT, None, clients=c, now=NOW)
    assert out["restored"] is None and why in out["skipped"]
    assert c["lambda"].calls == []


def test_restore_an_hour_after_the_last_one(mod):
    lam = FakeLambda(tags={"psr-last-restore": (NOW - timedelta(minutes=61)).isoformat()})
    assert mod.handler(ALARM_EVENT, None, clients=clients(lam), now=NOW) == {"restored": "psr"}
