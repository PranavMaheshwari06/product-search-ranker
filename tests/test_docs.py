"""Every result number in README, docs and the demo page is in reports/*.json; no banned words.

Checked: decimals and integers of 1,000 or more, in prose, tables and number-only code spans
(those may also be a named config value, CONFIG_VALUES). Not checked: code blocks and code spans
with text (commands), links, dates, shas, versions, the citation year, and integers below 1,000
(too many are structural: "top 100", "20 features"). A number passes if it is stored anywhere in
the reports; that it sits under the right key is left to review.
"""

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = [ROOT / "README.md"] + [
    p for p in sorted((ROOT / "docs").rglob("*.md")) if p.name not in ("SPEC.md", "CHECKS.md")
]
# The demo page quotes report values too.
DOCS.append(ROOT / "src" / "product_search_ranker" / "serve" / "static" / "index.html")
# Settings the docs quote, not results: gate margin, bootstrap and permutation counts, demo size,
# Lambda memory, the long-bullet threshold.
CONFIG_VALUES = {0.005, 10_000, 50_000, 3008, 2000}
BANNED = re.compile(r"production|real-time|state-of-the-art", re.IGNORECASE)
NOT_RESULTS = re.compile(
    r"```.*?```"  # code blocks
    r"|`(?![\d.,\s+-]+`)[^`\n]*`"  # code spans with text; number-only spans are checked
    r"|\]\([^)]*\)|https?://\S+"  # link targets, URLs
    r"|arXiv:\d+\.\d+|(?<=, )(?:19|20)\d{2}(?=\.(?:\s|$))"  # citation id and year
    r"|\d{4}-\d{2}-\d{2}|\b(?=[0-9a-f]*[a-f])[0-9a-f]{7,64}\b"  # dates, shas
    r"|\bgemini-[\w.-]+|Apache-2\.0"  # model names such as gemini-3.5-flash-lite, the licence
    r"|\b(?:Python|Airflow|Terraform|uv|torch|LightGBM) \d+(?:\.\d+)+"  # versions
    r"|\b(?:SPEC|section|Section|sections) \d+(?:\.\d+)*"  # references into docs/SPEC.md
    r"|within 0\.5%|longer than 2,000 characters",  # data card: count tolerance, a data check
    re.DOTALL,
)
NUMBER = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d*\.\d+|\d{4,})(?![.,]?\d)")


def _report_values() -> set[float]:
    values: set[float] = set()

    def walk(o) -> None:
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, (int, float)) and not isinstance(o, bool):
            values.add(round(abs(float(o)), 6))

    for path in sorted((ROOT / "reports").glob("*.json")):
        walk(json.loads(path.read_text()))
    return values


def numbers(text: str) -> list[str]:
    return NUMBER.findall(NOT_RESULTS.sub(" ", text))


def test_number_pattern():
    text = (
        "NDCG 0.742 [0.7383, 0.7458] on 11,373 queries, +0.0471, p ≤ 0.0001; `k = 60`, 2026-12-01"
    )
    assert numbers(text) == ["0.742", "0.7383", "0.7458", "11,373", "0.0471", "0.0001"]
    ok = "gemini-3.5-flash-lite on Python 3.12, top 100, arXiv:2206.06588, 2022. SPEC 4.2, 3e1d5f2"
    assert numbers(ok) == []
    caught = "12.5ms 1.5GB 3.2x 1234567 queries 2022 queries `0.9123` .5123 v0.9123 NDCG-0.9123"
    assert numbers(caught) == [
        "12.5", "1.5", "3.2", "1234567", "2022", "0.9123", ".5123", "0.9123", "0.9123",
    ]  # fmt: skip


def test_every_doc_exists():
    assert {"README.md", "decision_memo.md", "data_card.md"} <= {p.name for p in DOCS}
    assert len([p for p in DOCS if p.parent.name == "notes"]) == 7


@pytest.mark.parametrize("path", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_doc_numbers_come_from_reports(path):
    allowed = _report_values() | {round(v, 6) for v in CONFIG_VALUES}
    text = path.read_text()
    unknown = [n for n in numbers(text) if round(float(n.replace(",", "")), 6) not in allowed]
    assert not unknown, f"{path.name}: numbers not in reports/*.json: {unknown}"
    assert not BANNED.findall(text), f"{path.name}: banned words {BANNED.findall(text)}"
