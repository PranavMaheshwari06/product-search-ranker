"""Search API over the demo index (SPEC 12)."""

import logging
import os
import threading
import time
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

from product_search_ranker import config

STATIC = Path(__file__).parent / "static"
# A public demo: no generated API docs, and none of their CDN scripts to allow in the CSP.
app = FastAPI(title="product-search-ranker", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")

# The page loads only its own script and style files (no inline code) and calls only this origin.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000",  # browsers ignore it over plain http
}


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    return response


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
# After a failed load, answer 503 at once for a while: retrying the full load on every anonymous
# request would only burn compute (and Lambda budget) on a failure that will repeat.
RETRY_AFTER_S = 60
_failed_at: float | None = None


class IndexUnavailable(RuntimeError):
    pass


def get_index():
    """Load the demo index and the e5 query model once; concurrent first requests wait instead
    of loading them twice. Loading e5 here makes /health mean ready, and spares the first user."""
    global _index, _failed_at
    with _index_lock:
        if _index is None:
            if _failed_at is not None and time.monotonic() - _failed_at < RETRY_AFTER_S:
                raise IndexUnavailable
            from product_search_ranker.serve.demo_index import DemoIndex, _query_vectors

            try:
                index = DemoIndex(config.fixtures_mode())
                _query_vectors(["warm up"])
            # SystemExit (missing index) is a BaseException: it would kill the worker, not answer
            # 503. Anything else (e5 files missing offline, torch) is also a failed load.
            except (SystemExit, Exception) as e:
                logging.getLogger(__name__).error("demo index failed to load: %s", e, exc_info=True)
                _failed_at = time.monotonic()
                raise IndexUnavailable from None
            _index, _failed_at = index, None
        return _index


def reset_index() -> None:
    """Tests: forget the loaded index and any failed load."""
    global _index, _failed_at
    with _index_lock:
        _index = _failed_at = None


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
        xyz = index.query_xyz(q, locale)  # same cached candidates, no second encode
    if not results:
        ZERO_RESULTS.inc()
    return {"query": q, "locale": locale, "k": k, "query_xyz": xyz, "results": results}


@app.get("/explain")
def explain(
    q: Q, product_id: Annotated[str, Query(min_length=1, max_length=32)], locale: Locale = "us"
):
    REQUESTS.labels("explain").inc()
    why = get_index().explain(q.strip(), locale, product_id)
    if why is None:
        raise HTTPException(404, f"{product_id} is not among the candidates for this query")
    return why


@app.api_route("/health", methods=["GET", "HEAD"])
def health():
    REQUESTS.labels("health").inc()
    get_index()  # ready only when the index and model load (503 otherwise)
    return {"status": "ok"}


@app.get("/cloud")
def cloud():
    """Background points for the page; read from disk, so it answers before the model loads (and
    without importing the search stack)."""
    REQUESTS.labels("cloud").inc()
    path = config.indexes_dir(config.fixtures_mode()) / "demo" / "cloud.json"
    if not path.exists():
        raise HTTPException(404, "no cloud in the demo index")
    # Fixed per image; letting browsers keep it saves a Lambda call per page view.
    return FileResponse(
        path, media_type="application/json", headers={"Cache-Control": "public, max-age=3600"}
    )


@app.get("/metrics")
def metrics():
    # Off on the public Lambda; the local Compose API sets PSR_METRICS=1.
    if os.environ.get("PSR_METRICS") != "1":
        raise HTTPException(404)
    return Response(generate_latest(registry), media_type=CONTENT_TYPE_LATEST)


@app.api_route("/", methods=["GET", "HEAD"])
def index_page():
    return FileResponse(STATIC / "index.html")
