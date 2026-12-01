"""Search API over the demo index (SPEC 12)."""

import logging
import threading
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

from product_search_ranker import config

app = FastAPI(title="product-search-ranker")

# Own registry: re-importing the module (tests) must not hit duplicate-registration errors.
registry = CollectorRegistry()
SEARCH_SECONDS = Histogram("psr_search_seconds", "Time spent in /search", registry=registry)
ZERO_RESULTS = Counter("psr_zero_results_total", "/search calls with no results", registry=registry)
REQUESTS = Counter("psr_requests_total", "Requests", ["endpoint"], registry=registry)

# At least one non-space character, so blank queries fail validation like empty ones.
Q = Annotated[str, Query(min_length=1, max_length=200, pattern=r"\S")]
Locale = Literal["us", "es"]


_index = None
_index_lock = threading.Lock()


class IndexUnavailable(RuntimeError):
    pass


def get_index():
    """Load the demo index once; concurrent first requests wait instead of loading it twice."""
    global _index
    with _index_lock:
        if _index is None:
            from product_search_ranker.serve.demo_index import DemoIndex

            try:
                _index = DemoIndex(config.fixtures_mode())
            except SystemExit as e:  # a BaseException: it would kill the worker, not answer 503
                logging.getLogger(__name__).error("demo index failed to load: %s", e)
                raise IndexUnavailable from None
        return _index


def reset_index() -> None:
    """Tests: forget the loaded index."""
    global _index
    with _index_lock:
        _index = None


@app.exception_handler(IndexUnavailable)
def _unavailable(request: Request, exc: IndexUnavailable):
    return JSONResponse({"detail": "index unavailable"}, status_code=503)  # the cause is logged


@app.get("/search")
def search(q: Q, locale: Locale = "us", k: Annotated[int, Query(ge=1, le=100)] = 10):
    REQUESTS.labels("search").inc()
    index = get_index()  # the first call loads the index; keep that out of the timing
    q = q.strip()
    with SEARCH_SECONDS.time():
        results = index.search(q, locale, k)
    if not results:
        ZERO_RESULTS.inc()
    return {"query": q, "locale": locale, "k": k, "results": results}


@app.get("/explain")
def explain(
    q: Q, product_id: Annotated[str, Query(min_length=1, max_length=32)], locale: Locale = "us"
):
    REQUESTS.labels("explain").inc()
    why = get_index().explain(q.strip(), locale, product_id)
    if why is None:
        raise HTTPException(404, f"{product_id} is not among the candidates for this query")
    return why


@app.get("/health")
def health():
    REQUESTS.labels("health").inc()
    get_index()  # ready only when the index and model load (503 otherwise)
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def index_page():
    return FileResponse(Path(__file__).parent / "static" / "index.html")
