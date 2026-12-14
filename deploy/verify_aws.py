"""Measure a deployed Lambda function URL once and write what was seen to a JSON report.

Records numbers only, each next to a `how` string; it judges nothing. Exits non-zero if any
check errored (timeout, connection error, unexpected HTTP status, unmatched or failed REPORT
lines, AWS call failure), after writing the report.
"""

import argparse
import json
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
HEADERS = [
    "content-security-policy",
    "x-content-type-options",
    "strict-transport-security",
    "referrer-policy",
]
SEARCHES = [("usb cable", "us"), ("thick socks", "us"), ("cargador usb", "es")]
WARM_CALLS = 10
TIMEOUT_S = 30
FIRST_TIMEOUT_S = 125  # above the function timeout (120 s): a slow cold start is measured
LOG_SKEW_MS = 60_000
POLL_S = 5
REPORT_KEYS = {
    "RequestId": ("request_id", str),
    "Duration": ("duration_ms", float),
    "Billed Duration": ("billed_duration_ms", float),
    "Memory Size": ("memory_size_mb", int),
    "Max Memory Used": ("max_memory_used_mb", int),
    "Init Duration": ("init_duration_ms", float),
    "Status": ("status", str),
    "Error Type": ("error_type", str),
}
OPTIONAL = {"init_duration_ms", "status", "error_type"}
REQUIRED = {name for name, _ in REPORT_KEYS.values()} - OPTIONAL


class NoRedirect(urllib.request.HTTPRedirectHandler):
    # A 30x is recorded as is, not replaced by the status and headers of the page it points to.
    def redirect_request(self, *args, **kwargs):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def parse_report_line(line: str) -> dict:
    # The XRAY suffix, when tracing is on, comes after a newline in the same log event.
    first = line.split("\n", 1)[0]
    if not first.startswith("REPORT RequestId: "):
        raise ValueError(f"not a REPORT line: {line!r}")
    rec = dict.fromkeys(OPTIONAL)
    for field in first.removeprefix("REPORT ").split("\t"):
        key, sep, value = field.partition(": ")
        if not sep or key not in REPORT_KEYS:
            continue
        name, cast = REPORT_KEYS[key]
        try:
            rec[name] = value.strip() if cast is str else cast(value.split()[0])
        except (IndexError, ValueError) as e:
            raise ValueError(f"bad {key!r} in REPORT line: {line!r}") from e
    missing = REQUIRED - rec.keys()
    if missing:
        raise ValueError(f"REPORT line missing {sorted(missing)}: {line!r}")
    return rec


def summarize_latency(values_ms: list[float]) -> dict:
    if not values_ms:
        raise ValueError("no latency values")
    return {
        "n": len(values_ms),
        "min_ms": min(values_ms),
        "median_ms": statistics.median(values_ms),
        "max_ms": max(values_ms),
        "values_ms": list(values_ms),
    }


def summarize_reports(records: list[dict]) -> dict:
    if not records:
        raise ValueError("no REPORT records")
    durations = [r["duration_ms"] for r in records]
    return {
        "count": len(records),
        "max_memory_used_mb": max(r["max_memory_used_mb"] for r in records),
        "init_durations_ms": [
            r["init_duration_ms"] for r in records if r["init_duration_ms"] is not None
        ],
        "n_with_status": sum(r["status"] is not None for r in records),
        "duration_min_ms": min(durations),
        "duration_median_ms": statistics.median(durations),
        "duration_max_ms": max(durations),
    }


def fetch(method: str, url: str, headers: dict | None = None, timeout: float = TIMEOUT_S) -> dict:
    req = urllib.request.Request(url, method=method, headers=headers or {})
    start = time.perf_counter()
    try:
        try:
            resp = OPENER.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            resp = e  # a 4xx/5xx/30x is still a response: read and time it the same way
        with resp:
            body = resp.read()
        status, resp_headers = resp.status, resp.headers
    except Exception as e:  # timeouts, DNS, TLS, refused: recorded, and the run exits non-zero
        return {"error": f"{type(e).__name__}: {e}", "elapsed_ms": None}
    elapsed = (time.perf_counter() - start) * 1000
    return {
        "status": status,
        "elapsed_ms": elapsed,
        "headers": resp_headers,
        "body": body,
        "request_id": resp_headers.get("x-amzn-RequestId"),
    }


def log_messages(logs, function_name: str, pattern: str, start_ms: int) -> list[str]:
    pages = logs.get_paginator("filter_log_events").paginate(
        logGroupName=f"/aws/lambda/{function_name}", filterPattern=pattern, startTime=start_ms
    )
    return [event["message"] for page in pages for event in page["events"]]


def http_check(
    base: str,
    method: str,
    path: str,
    expect: int = 200,
    origin: bool = False,
    want_headers: bool = False,
) -> dict:
    sent = {"Origin": "https://example.com"} if origin else {}
    r = fetch(method, base + path, sent)
    check = {"method": method, "path": path, "expected_status": expect, "request_headers": sent}
    if "error" in r:
        return check | {"error": r["error"]}
    check |= {"status": r["status"], "elapsed_ms": r["elapsed_ms"], "request_id": r["request_id"]}
    if r["status"] != expect:
        check["error"] = f"HTTP {r['status']}, expected {expect}"
    if want_headers:
        check["response_headers"] = {h: r["headers"].get(h) for h in HEADERS}
        check["access_control_allow_origin_absent"] = (
            r["headers"].get("access-control-allow-origin") is None
        )
    if path.startswith("/search?"):
        check["n_results"] = None
        if r["status"] == 200:
            try:
                check["n_results"] = len(json.loads(r["body"])["results"])
            except Exception as e:
                check["error"] = f"{type(e).__name__}: {e}"
    return check


def search_path(q: str, locale: str) -> str:
    return "/search?" + urllib.parse.urlencode({"q": q, "locale": locale, "k": 10})


def git_sha() -> str:
    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    sha = git("rev-parse", "--short", "HEAD")
    # Untracked files count: an uncommitted copy of this script must not look like HEAD.
    return sha + "-dirty" if git("status", "--porcelain") else sha


def measure_http(base: str, region: str) -> tuple[dict, dict, list]:
    """Returns (http section, latency section, every response this run got, in order)."""
    net = (
        "time.perf_counter around the request plus full body read, on the client machine; "
        f"includes the network path from the client to {region} and a new TCP+TLS connection "
        "per call (no keep-alive)"
    )
    first = fetch("GET", base + "/health", timeout=FIRST_TIMEOUT_S)
    latency = {
        "first_call": {
            "path": "/health",
            "status": first.get("status"),
            "elapsed_ms": first["elapsed_ms"],
            "request_id": first.get("request_id"),
            "how": f"first call of this run, timeout {FIRST_TIMEOUT_S} s; cold or warm is read "
            f"from its REPORT line (lambda_logs.first_call_report); {net}",
        }
    }
    if "error" in first:
        latency["first_call"]["error"] = first["error"]
    elif first["status"] != 200:
        latency["first_call"]["error"] = f"HTTP {first['status']}, expected 200"
    usb = search_path("usb cable", "us")
    checks = [
        http_check(base, "GET", "/", want_headers=True),
        http_check(base, "HEAD", "/"),
        http_check(base, "GET", "/health"),
        http_check(base, "GET", usb, origin=True, want_headers=True),
        *(http_check(base, "GET", search_path(q, loc)) for q, loc in SEARCHES[1:]),
        http_check(base, "GET", "/docs", expect=404),
    ]
    http = {
        "checks": checks,
        "how": f"one request per check, sequential, timeout {TIMEOUT_S} s, redirects not "
        f"followed; {net}",
    }
    warm = [fetch("GET", base + usb) for _ in range(WARM_CALLS)]
    ok = [r for r in warm if r.get("status") == 200]
    latency["warm_search"] = {
        "path": usb,
        "statuses": [r.get("status") for r in warm],
        "errors": [
            r.get("error") or f"HTTP {r['status']}, expected 200" for r in warm if r not in ok
        ],
        "summary": summarize_latency([r["elapsed_ms"] for r in ok]) if ok else None,
        "how": f"{WARM_CALLS} sequential GET calls after the http checks; only status-200 calls "
        f"are in the summary, the rest are listed in errors; {net}",
    }
    responses = [first, *checks, *warm]
    return http, latency, responses


def measure_logs(
    session, function_name: str, start_ms: int, request_ids: list[str], first_id, log_wait: float
) -> dict:
    logs = session.client("logs")
    ids = set(request_ids)
    t0 = time.monotonic()
    while True:
        messages = log_messages(logs, function_name, '"REPORT RequestId"', start_ms)
        records, unparsed = [], []
        for m in messages:
            try:
                records.append(parse_report_line(m))
            except ValueError:
                unparsed.append(m)
        mine = [r for r in records if r["request_id"] in ids]
        waited = time.monotonic() - t0
        if len(mine) >= len(ids) or waited >= log_wait:
            break
        time.sleep(POLL_S)
    ro = log_messages(logs, function_name, '?"Read-only file system" ?"Errno 30"', start_ms)
    errors = []
    if not ids:
        errors.append("no response carried x-amzn-RequestId; REPORT lines cannot be matched")
    elif len(mine) < len(ids):
        errors.append(f"matched {len(mine)} of {len(ids)} request ids to REPORT lines")
    if unparsed:
        errors.append(f"{len(unparsed)} REPORT lines could not be parsed")
    if any(r["status"] is not None for r in mine):
        errors.append("REPORT lines of this run carry a Status (timeout or error)")
    if ro:
        errors.append(f"{len(ro)} read-only filesystem log lines")
    return {
        "how": f"CloudWatch Logs filter_log_events on /aws/lambda/{function_name}, all pages, "
        f"from run start minus {LOG_SKEW_MS // 1000} s; records are only the REPORT lines whose "
        "RequestId equals an x-amzn-RequestId header this run received",
        "wait": {
            "request_ids": len(ids),
            "matched": len(mine),
            "waited_s": waited,
            "how": f"polled every {POLL_S} s until every request id was matched or --log-wait "
            "seconds passed",
        },
        "records": mine,
        "other_reports_in_window": len(records) - len(mine),
        "unparsed": unparsed,
        "summary": summarize_reports(mine) if mine else None,
        "summary_how": "init_durations_ms lists the matched REPORT lines with an Init Duration "
        "(cold starts)",
        "first_call_report": next((r for r in mine if r["request_id"] == first_id), None),
        "read_only_fs": {
            "count": len(ro),
            "first_messages": ro[:5],
            "how": 'filterPattern ?"Read-only file system" ?"Errno 30", same window, any request',
        },
        "errors": errors,
    }


def measure_config(session, function_name: str) -> dict:
    lam = session.client("lambda")
    cfg = lam.get_function_configuration(FunctionName=function_name)
    conc = lam.get_function_concurrency(FunctionName=function_name)
    return {
        "MemorySize": cfg["MemorySize"],
        "Timeout": cfg["Timeout"],
        "PackageType": cfg["PackageType"],
        "Architectures": cfg.get("Architectures"),
        "ReservedConcurrentExecutions": conc.get("ReservedConcurrentExecutions"),
        "how": "lambda get_function_configuration and get_function_concurrency; "
        "ReservedConcurrentExecutions null means no reserved concurrency is set",
    }


def has_error(node) -> bool:
    if isinstance(node, dict):
        return bool(node.get("error") or node.get("errors")) or any(
            has_error(v) for v in node.values()
        )
    if isinstance(node, list):
        return any(has_error(v) for v in node)
    return False


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--function-url", required=True)
    p.add_argument("--function-name", required=True)
    p.add_argument("--profile", required=True)
    p.add_argument("--region", required=True)
    p.add_argument("--out", type=Path, default=ROOT / "reports" / "aws_live.json")
    p.add_argument("--log-wait", type=float, default=60)
    args = p.parse_args(argv)

    # Fail before the first request: a bad profile found later would waste the cold start.
    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    if session.get_credentials() is None:
        p.error(f"no AWS credentials found for profile {args.profile}")
    start_ms = int(time.time() * 1000)
    report = {
        "date": datetime.now(UTC).isoformat(),
        "region": args.region,
        "function_name": args.function_name,
        "function_url_host": urllib.parse.urlsplit(args.function_url).hostname,
        "script": "deploy/verify_aws.py",
        "git_sha": git_sha(),
    }
    http, latency, responses = measure_http(args.function_url.rstrip("/"), args.region)
    report |= {"http": http, "latency": latency}

    request_ids = [r["request_id"] for r in responses if r.get("request_id")]
    # AWS failures are recorded in the report so the HTTP measurements are not lost.
    try:
        report["lambda_logs"] = measure_logs(
            session,
            args.function_name,
            start_ms - LOG_SKEW_MS,
            request_ids,
            latency["first_call"]["request_id"],
            args.log_wait,
        )
    except Exception as e:
        report["lambda_logs"] = {"error": f"{type(e).__name__}: {e}"}
    try:
        report["lambda_config"] = measure_config(session, args.function_name)
    except Exception as e:
        report["lambda_config"] = {"error": f"{type(e).__name__}: {e}"}

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    errored = has_error(report)
    print(f"wrote {args.out}; errors: {'yes' if errored else 'none'}")
    return 1 if errored else 0


if __name__ == "__main__":
    sys.exit(main())
