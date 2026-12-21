"""Lambda entry point: the FastAPI app behind Mangum."""

import os

from mangum import Mangum

from product_search_ranker.serve import app as api

# Off by default: Lambda caps init at 10 s and re-runs a longer init inside the first request,
# and the index load took 21 s on 2026-12-16 (reports/aws_checks.json). Final measures both.
if os.environ.get("PSR_LOAD_AT_INIT") == "1":
    try:
        api.get_index()
    except api.IndexUnavailable:
        pass  # logged by get_index; requests answer 503 until RETRY_AFTER_S has passed

handler = Mangum(api.app, lifespan="off")
