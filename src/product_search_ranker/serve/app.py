"""Search API over the demo index (SPEC 12)."""

import json
import logging
import os
import threading
import time
from contextlib import contextmanager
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
from starlette.middleware.gzip import GZipMiddleware

from product_search_ranker import config

STATIC = Path(__file__).parent / "static"
# A public demo: no generated API docs, and none of their CDN scripts to allow in the CSP.
app = FastAPI(title="product-search-ranker", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")
app.add_middleware(GZipMiddleware, minimum_size=500)
log = logging.getLogger(__name__)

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
async def _headers_and_log(request: Request, call_next):
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:  # without this, a failed request has no log line and no security headers
        log.exception("request failed: %s", request.url.path[:128])
        response = JSONResponse({"detail": "internal error"}, status_code=500)
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith("/static/") and response.status_code < 400:
        # Not fingerprinted, so an hour, not a year: a new image's page is seen within the hour.
        response.headers["Cache-Control"] = "public, max-age=3600"
    # One line per request for CloudWatch: the path only, never the query string (it holds q),
    # and cut short: the caller picks the path and log volume is billed.
    ms = round((time.perf_counter() - start) * 1000, 1)
    print(json.dumps({"path": request.url.path[:128], "status": response.status_code, "ms": ms}))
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


def get_index(wait: bool = True):
    """Load the demo index and the e5 query model once; concurrent first requests wait instead
    of loading them twice. Loading e5 here makes /health mean ready, and spares the first user.
    With wait=False a load already running answers "loading" at once instead of queueing."""
    global _index, _failed_at
    if _index is not None:  # loaded: no lock, so a probe cannot collide with a request
        return _index
    if not _index_lock.acquire(blocking=wait):
        raise IndexUnavailable("loading")
    try:
        if _index is None:
            if _failed_at is not None and time.monotonic() - _failed_at < RETRY_AFTER_S:
                raise IndexUnavailable
            try:
                from product_search_ranker.serve.demo_index import DemoIndex, _query_vectors

                index = DemoIndex(config.fixtures_mode())
                _query_vectors(["warm up"])
            # SystemExit (missing index) is a BaseException: it would kill the worker, not answer
            # 503. Anything else (an import error, e5 files missing offline, torch) is also a
            # failed load, cached like the others.
            except (SystemExit, Exception) as e:
                log.error("demo index failed to load: %s", e, exc_info=True)
                _failed_at = time.monotonic()
                raise IndexUnavailable from None
            _index, _failed_at = index, None
        return _index
    finally:
        _index_lock.release()


@contextmanager
def _loaded_index():
    """The index for one request. dense.encode raises SystemExit on non-finite embeddings; inside
    a request that must answer 503, not escape the worker (it would surface as a cancelled task)."""
    index = get_index()
    try:
        yield index
    except SystemExit as e:
        log.error("request failed: %s", e)
        raise IndexUnavailable from None


def reset_index() -> None:
    """Tests: forget the loaded index and any failed load."""
    global _index, _failed_at
    with _index_lock:
        _index = _failed_at = None


@app.exception_handler(IndexUnavailable)
def _unavailable(request: Request, exc: IndexUnavailable):
    # The cause is logged; Retry-After tells a client when another try can succeed.
    return JSONResponse(
        {"detail": str(exc) or "index unavailable"},
        status_code=503,
        headers={"Retry-After": str(RETRY_AFTER_S)},
    )


@app.get("/search")
def search(q: Q, locale: Locale = "us", k: Annotated[int, Query(ge=1, le=100)] = 10):
    REQUESTS.labels("search").inc()
    q = q.strip()
    # The first call loads the index (entered first, so outside the timing).
    with _loaded_index() as index, SEARCH_SECONDS.time():
        results = index.search(q, locale, k)
        xyz = index.query_xyz(q, locale)  # same cached candidates, no second encode
    if not results:
        ZERO_RESULTS.inc()
    return {"query": q, "locale": locale, "k": len(results), "query_xyz": xyz, "results": results}


@app.get("/explain")
def explain(
    q: Q, product_id: Annotated[str, Query(min_length=1, max_length=32)], locale: Locale = "us"
):
    REQUESTS.labels("explain").inc()
    with _loaded_index() as index:
        why = index.explain(q.strip(), locale, product_id)
    if why is None:  # also when no query word survives tokenization: then there are none
        raise HTTPException(404, "product not among this query's candidates")
    return why


@app.api_route("/health", methods=["GET", "HEAD"])
def health():
    REQUESTS.labels("health").inc()
    # Ready only when the index and model load (503 otherwise); a probe during a load answers
    # "loading" at once instead of holding a worker until it ends.
    get_index(wait=False)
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
