import base64
import gzip
import importlib
import json
import re
import shutil
import threading

import pytest
from fastapi.testclient import TestClient
from mangum import Mangum

from product_search_ranker.cli import main
from product_search_ranker.rank import features
from product_search_ranker.retrieval import dense
from product_search_ranker.serve import app as api
from product_search_ranker.serve import lambda_handler

from .conftest import FIXTURE, fake_encode


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    """Fixture data, a trained fixture model and a 600-product demo index behind the API."""
    root = tmp_path_factory.mktemp("home")
    (root / "tests" / "fixtures").mkdir(parents=True)
    shutil.copy(FIXTURE, root / "tests" / "fixtures" / FIXTURE.name)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PSR_HOME", str(root))
        mp.setenv("PSR_DATA_MODE", "fixtures")
        mp.setattr(dense, "encode", fake_encode)
        main(["--fixtures", "prepare"])
        main(["--fixtures", "train"])
        main(["--fixtures", "build-demo", "--n-products", "600"])
        api.reset_index()
        yield TestClient(api.app)
        api.reset_index()


def test_search_returns_k_ranked_results(client):
    r = client.get("/search", params={"q": "usb cable", "k": 5})
    assert r.status_code == 200
    results = r.json()["results"]
    assert [h["rank"] for h in results] == [1, 2, 3, 4, 5]
    scores = [h["score"] for h in results]
    assert scores == sorted(scores, reverse=True)


def test_explain_adds_up_to_the_score(client):
    top = client.get("/search", params={"q": "usb cable"}).json()["results"][0]
    r = client.get("/explain", params={"q": "usb cable", "product_id": top["product_id"]})
    assert r.status_code == 200
    why = r.json()
    assert list(why["contributions"]) == features.FEATURES
    assert why["bias"] + sum(why["contributions"].values()) == pytest.approx(top["score"], abs=1e-6)


def _count(name, **labels):
    return api.registry.get_sample_value(name, labels) or 0.0


def test_metrics_count_searches(client):
    before = _count("psr_requests_total", endpoint="search")
    timed = _count("psr_search_seconds_count")
    client.get("/search", params={"q": "usb cable"})
    client.get("/search", params={"q": "usb", "k": 0})  # 422: rejected before the handler
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PSR_METRICS", "1")
        text = client.get("/metrics").text
    for name in ("psr_search_seconds", "psr_zero_results_total", "psr_requests_total"):
        assert name in text
    assert _count("psr_requests_total", endpoint="search") == before + 1
    assert _count("psr_search_seconds_count") == timed + 1


def test_metrics_are_off_unless_enabled(client, monkeypatch):
    monkeypatch.delenv("PSR_METRICS", raising=False)
    assert client.get("/metrics").status_code == 404


def test_search_places_query_and_results_in_the_cloud(client):
    body = client.get("/search", params={"q": "usb cable", "k": 5}).json()
    assert len(body["query_xyz"]) == 3
    for h in body["results"]:
        assert len(h["xyz"]) == 3
        assert 1 <= h["dense_rank"] <= 100
        assert h["bm25_rank"] is None or 1 <= h["bm25_rank"] <= 100
    assert any(h["bm25_rank"] for h in body["results"])  # "usb cable" matches words


def test_cloud_is_served_without_loading_the_model(client, monkeypatch):
    api.reset_index()
    r = client.get("/cloud")
    assert r.status_code == 200
    cloud = r.json()
    assert 0.0 < cloud["variance_3d"] <= 1.0
    assert cloud["points"] and all(len(p) == 3 for p in cloud["points"])
    assert api._index is None


def test_query_without_words_is_a_counted_zero_result(client):
    zero = _count("psr_zero_results_total")
    r = client.get("/search", params={"q": "!!! ??"})
    assert r.status_code == 200 and r.json()["results"] == []
    assert r.json()["query_xyz"] is None
    assert _count("psr_zero_results_total") == zero + 1


def test_missing_index_answers_503(client, monkeypatch, tmp_path):
    api.reset_index()
    monkeypatch.setenv("PSR_HOME", str(tmp_path))
    try:
        assert client.get("/health").status_code == 503
        r = client.get("/search", params={"q": "usb"})
        assert r.status_code == 503
        assert r.headers["retry-after"] == str(api.RETRY_AFTER_S)
    finally:
        api.reset_index()


def test_health_and_page(client):
    assert client.get("/health").json() == {"status": "ok"}
    page = client.get("/")
    assert page.status_code == 200
    assert "<form" in page.text
    for path in ("/static/app.js", "/static/app.css", "/cloud"):
        assert client.get(path).status_code == 200


def test_health_loads_the_query_model(client, monkeypatch):
    """Ready means the e5 model is loaded too, so no user request pays for it."""
    calls = []
    monkeypatch.setattr(dense, "encode", lambda texts: calls.append(texts) or fake_encode(texts))
    api.reset_index()
    assert client.get("/health").status_code == 200
    assert len(calls) == 1


def test_query_model_failure_answers_503(client, monkeypatch):
    def broken(texts):
        raise OSError("model files missing")

    monkeypatch.setattr(dense, "encode", broken)
    api.reset_index()
    try:
        assert client.get("/health").status_code == 503
        # Within RETRY_AFTER_S the failure is answered at once, without loading again.
        monkeypatch.setattr(dense, "encode", fake_encode)
        assert client.get("/health").status_code == 503
        monkeypatch.setattr(api, "RETRY_AFTER_S", 0)
        assert client.get("/health").status_code == 200
    finally:
        monkeypatch.setattr(dense, "encode", fake_encode)
        api.reset_index()


def test_security_headers_and_no_inline_code(client):
    for path in ("/", "/search?q=usb", "/static/app.js", "/search?q=usb&k=0"):  # 422 too
        h = client.get(path).headers
        assert "script-src 'self'" in h["content-security-policy"]
        assert "frame-ancestors 'none'" in h["content-security-policy"]
        assert h["x-content-type-options"] == "nosniff"
    page = client.get("/").text
    # CSP allows no inline code: no inline script or style, no style or event-handler attributes.
    assert "<script>" not in page and "<style>" not in page
    assert not re.search(r"\sstyle=|\son[a-z]+=", page)


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_off(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("path", ["/", "/health"])
def test_head_is_answered(client, path):
    assert client.head(path).status_code == 200


@pytest.mark.parametrize(
    "path, params, status",
    [
        ("/search", {"q": "  "}, 422),
        ("/search", {"q": ""}, 422),
        ("/search", {"q": "x" * 201}, 422),
        ("/search", {"q": "usb", "locale": "de"}, 422),
        ("/search", {"q": "usb", "k": 0}, 422),
        ("/search", {"q": "usb", "k": 101}, 422),
        ("/explain", {"q": "usb", "product_id": "x" * 33}, 422),
        ("/explain", {"q": "usb cable", "product_id": "not-a-product"}, 404),
        ("/explain", {"q": "!!!", "product_id": "B000"}, 404),
    ],
)
def test_validation(client, path, params, status):
    assert client.get(path, params=params).status_code == status


def test_lambda_handler_wraps_the_app():
    assert isinstance(lambda_handler.handler, Mangum)


def test_search_reports_the_number_of_results_returned(client):
    body = client.get("/search", params={"q": "!!! ??", "k": 5}).json()
    assert body["results"] == [] and body["k"] == 0


def _url_event(path: str, query: str = "") -> dict:
    """A Lambda function URL event (payload format 2.0), as the live URL sends it."""
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": query,
        "headers": {"host": "x.lambda-url.eu-central-1.on.aws", "accept-encoding": "gzip"},
        "requestContext": {
            "http": {"method": "GET", "path": path, "protocol": "HTTP/1.1", "sourceIp": "1.2.3.4"},
            "domainName": "x.lambda-url.eu-central-1.on.aws",
            "requestId": "r",
            "stage": "$default",
            "timeEpoch": 0,
        },
        "isBase64Encoded": False,
    }


def test_lambda_url_event_round_trip(client):
    out = lambda_handler.handler(_url_event("/search", "q=usb+cable&k=3"), None)
    assert out["statusCode"] == 200
    assert out["headers"]["content-encoding"] == "gzip"
    body = gzip.decompress(base64.b64decode(out["body"])) if out["isBase64Encoded"] else out["body"]
    assert len(json.loads(body)["results"]) == 3


def test_lambda_loads_the_index_at_init_only_when_asked(monkeypatch):
    calls = []
    monkeypatch.setattr(api, "get_index", lambda: calls.append(1))
    monkeypatch.delenv("PSR_LOAD_AT_INIT", raising=False)
    importlib.reload(lambda_handler)
    assert calls == []
    monkeypatch.setenv("PSR_LOAD_AT_INIT", "1")
    importlib.reload(lambda_handler)
    assert calls == [1]

    def failing():
        raise api.IndexUnavailable

    monkeypatch.setattr(api, "get_index", failing)
    importlib.reload(lambda_handler)  # a failed load still imports; requests answer 503
    monkeypatch.undo()
    importlib.reload(lambda_handler)


def test_concurrent_first_requests_load_once(monkeypatch, fake_dense):
    from product_search_ranker.serve import demo_index

    built, started, release = [], threading.Event(), threading.Event()

    def slow_index(fixtures):
        started.set()
        release.wait(5)
        built.append(1)
        return object()

    monkeypatch.setattr(demo_index, "DemoIndex", slow_index)
    api.reset_index()
    got = []
    threads = [threading.Thread(target=lambda: got.append(api.get_index())) for _ in range(3)]
    try:
        for t in threads:
            t.start()
        assert started.wait(5)
        # A readiness probe during the load answers at once instead of queueing behind it.
        r = TestClient(api.app).get("/health")
        assert (r.status_code, r.json()["detail"]) == (503, "loading")
        release.set()
        for t in threads:
            t.join(5)
        assert built == [1] and len(got) == 3 and len({id(i) for i in got}) == 1
    finally:
        release.set()
        api.reset_index()


def test_system_exit_at_request_time_answers_503(client, monkeypatch):
    client.get("/health")  # loaded

    def non_finite(texts):
        raise SystemExit("non-finite embeddings")

    monkeypatch.setattr(dense, "encode", non_finite)
    for path, params in (
        ("/search", {"q": "never seen before 1"}),
        ("/explain", {"q": "never seen before 2", "product_id": "B000"}),
    ):
        r = client.get(path, params=params)
        assert r.status_code == 503 and "retry-after" in r.headers
    assert api._index is not None  # the loaded index stays; only that request failed


def test_one_log_line_per_request_without_the_query(client, capsys):
    capsys.readouterr()
    client.get("/search", params={"q": "secretword cable"})
    out, err = capsys.readouterr()
    lines = [json.loads(x) for x in out.splitlines() if x.startswith("{")]
    assert [(x["path"], x["status"]) for x in lines] == [("/search", 200)]
    assert "secretword" not in out + err


def test_a_request_that_raises_is_logged_and_keeps_the_headers(client, monkeypatch, capsys):
    client.get("/health")

    def broken(*args):
        raise RuntimeError("boom")

    monkeypatch.setattr(api._index, "explain", broken)
    capsys.readouterr()
    r = client.get("/explain", params={"q": "usb", "product_id": "B000"})
    assert r.status_code == 500 and "content-security-policy" in r.headers
    assert '"status": 500' in capsys.readouterr().out


def test_missing_static_file_is_not_cached(client):
    r = client.get("/static/nope.js")
    assert r.status_code == 404 and "cache-control" not in r.headers


def test_a_long_path_is_cut_in_the_log(client, capsys):
    capsys.readouterr()
    client.get("/" + "a" * 5000)
    lines = [json.loads(x) for x in capsys.readouterr().out.splitlines() if x.startswith("{")]
    assert [len(x["path"]) for x in lines] == [128]


def test_static_files_are_compressed_and_cached(client):
    r = client.get("/static/app.js", headers={"Accept-Encoding": "gzip"})
    assert r.headers["content-encoding"] == "gzip"
    assert r.headers["cache-control"] == "public, max-age=3600"
    assert "script-src 'self'" in r.headers["content-security-policy"]
