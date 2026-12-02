import importlib.util
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / "deploy" / "terraform" / "aws" / "kill_switch.py"


class FakeLambda:
    def __init__(self):
        self.calls = []

    def put_function_concurrency(self, **kwargs):
        self.calls.append(kwargs)


def test_kill_switch_sets_concurrency_to_zero(monkeypatch):
    spec = importlib.util.spec_from_file_location("kill_switch", PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("TARGET_FUNCTION", "psr")
    fake = FakeLambda()
    assert mod.handler({"Records": []}, None, client=fake) == {"stopped": "psr"}
    assert fake.calls == [{"FunctionName": "psr", "ReservedConcurrentExecutions": 0}]
