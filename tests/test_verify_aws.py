import importlib.util
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

PATH = Path(__file__).resolve().parents[1] / "deploy" / "verify_aws.py"
spec = importlib.util.spec_from_file_location("verify_aws", PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

RID = "3f1c9a2e-8b7d-4c11-9a35-1e2f3a4b5c6d"
COLD = (
    f"REPORT RequestId: {RID}\tDuration: 102.25 ms\tBilled Duration: 20102 ms\t"
    "Memory Size: 3008 MB\tMax Memory Used: 1312 MB\tInit Duration: 19893.41 ms\t\n"
)
WARM = (
    "REPORT RequestId: 0a0b\tDuration: 41.5 ms\tBilled Duration: 42 ms\t"
    "Memory Size: 3008 MB\tMax Memory Used: 1320 MB\t\n"
    "XRAY TraceId: 1-abc\tSegmentId: def\tSampled: true\t\n"
)
TIMEOUT = (
    "REPORT RequestId: t1\tDuration: 60000.00 ms\tBilled Duration: 60000 ms\t"
    "Memory Size: 3008 MB\tMax Memory Used: 1400 MB\tStatus: timeout\n"
)


def test_parse_report_line_cold():
    assert mod.parse_report_line(COLD) == {
        "request_id": RID,
        "duration_ms": 102.25,
        "billed_duration_ms": 20102.0,
        "memory_size_mb": 3008,
        "max_memory_used_mb": 1312,
        "init_duration_ms": 19893.41,
        "status": None,
        "error_type": None,
    }


def test_parse_report_line_warm_ignores_xray_suffix():
    rec = mod.parse_report_line(WARM)
    assert rec["init_duration_ms"] is None
    assert rec["request_id"] == "0a0b"
    assert rec["duration_ms"] == 41.5
    assert rec["max_memory_used_mb"] == 1320


def test_parse_report_line_keeps_status():
    rec = mod.parse_report_line(TIMEOUT)
    assert rec["status"] == "timeout"
    assert rec["duration_ms"] == 60000.0


@pytest.mark.parametrize(
    "line",
    [
        "START RequestId: x Version: $LATEST",
        "REPORT RequestId: x\tDuration: 1 ms\t",
        "",
        COLD.replace("Duration: 102.25 ms", "Duration: "),
        COLD.replace("Duration: 102.25 ms", "Duration: n/a ms"),
    ],
)
def test_parse_report_line_rejects_bad_lines(line):
    with pytest.raises(ValueError):
        mod.parse_report_line(line)


def test_summarize_latency_exact():
    assert mod.summarize_latency([120.5, 98.0, 101.25, 99.5]) == {
        "n": 4,
        "min_ms": 98.0,
        "median_ms": 100.375,
        "max_ms": 120.5,
        "values_ms": [120.5, 98.0, 101.25, 99.5],
    }


def test_summaries_reject_empty_input():
    with pytest.raises(ValueError):
        mod.summarize_latency([])
    with pytest.raises(ValueError):
        mod.summarize_reports([])


def test_summarize_reports():
    cold, warm, timeout = (mod.parse_report_line(x) for x in (COLD, WARM, TIMEOUT))
    assert mod.summarize_reports([cold, warm, timeout]) == {
        "count": 3,
        "max_memory_used_mb": 1400,
        "init_durations_ms": [19893.41],
        "n_with_status": 1,
        "duration_min_ms": 41.5,
        "duration_median_ms": 102.25,
        "duration_max_ms": 60000.0,
    }


def test_log_messages_reads_all_pages():
    class Paginator:
        def paginate(self, **kwargs):
            assert kwargs["logGroupName"] == "/aws/lambda/psr"
            return [{"events": [{"message": "a"}]}, {"events": [{"message": "b"}]}]

    class Logs:
        def get_paginator(self, name):
            assert name == "filter_log_events"
            return Paginator()

    assert mod.log_messages(Logs(), "psr", '"REPORT RequestId"', 0) == ["a", "b"]


def test_has_error():
    assert not mod.has_error({"a": [{"status": 200}], "errors": []})
    assert mod.has_error({"a": [{"status": 200}, {"error": "HTTP 429, expected 200"}]})
    assert mod.has_error({"x": {"errors": ["matched 3 of 4"]}})


def test_http_check_flags_an_unexpected_status(monkeypatch):
    def fake(status):
        return lambda *a, **k: {
            "status": status,
            "elapsed_ms": 5.0,
            "headers": {},
            "body": b'{"results": []}',
            "request_id": "r",
        }

    monkeypatch.setattr(mod, "fetch", fake(429))
    check = mod.http_check("http://h", "GET", "/search?q=a")
    assert check["status"] == 429 and check["error"] == "HTTP 429, expected 200"
    assert check["n_results"] is None
    monkeypatch.setattr(mod, "fetch", fake(404))
    assert "error" not in mod.http_check("http://h", "GET", "/docs", expect=404)


def test_fetch_records_error_statuses_and_does_not_follow_redirects():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/moved":
                self.send_response(302)
                self.send_header("Location", "/ok")
            else:
                self.send_response(429)
                self.send_header("x-amzn-RequestId", "abc")
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        limited = mod.fetch("GET", base + "/x", timeout=5)
        moved = mod.fetch("GET", base + "/moved", timeout=5)
    finally:
        server.shutdown()
    assert limited["status"] == 429 and limited["request_id"] == "abc"
    assert limited["elapsed_ms"] > 0
    assert moved["status"] == 302
