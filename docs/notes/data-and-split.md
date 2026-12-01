# Data and split

## Problem
The ranking study needs a public dataset where every query-product pair has a human relevance
label, and a split that never lets a query sit in two parts. ESCI (Amazon Shopping Queries,
Apache-2.0) has both, but it ships as large parquet files with several versions and three
languages. The raw data has to be cut down, joined and cleaned before any system can be scored,
and each cut changes what the results mean. This note records those cuts. The licence notice and
the paper citation (Reddy et al., arXiv:2206.06588) stay in the README and `docs/data_card.md`.

## Options considered
- Full ESCI instead of `small_version`: more queries, but the official Task 1 re-ranking set is the
  reduced one. We kept `small_version == 1`.
- Add Japanese as a third locale: shows more languages, but BM25 would need a Japanese tokenizer
  and the dense model is a small multilingual one. We kept `us` and `es` only. This is a scope
  limit, not a finding about Japanese.
- Validation split by DuckDB `hash()`: short to write, but the split could change if DuckDB changes
  its hash function. A fixed integer rule on `query_id` does not depend on a library version.

## Decision
`psr prepare` reads the parquet files with DuckDB, keeps `small_version == 1` and the two locales,
and joins examples to products on `(product_id, product_locale)`. HTML tags are removed and
whitespace is collapsed; raw lengths are kept as `*_raw_len` columns for the features.
The official `split` column gives train and test. Validation is the train queries where
`((query_id * 2654435761) % 4294967296) // 65536 % 10 == 0`, so a query is in exactly one split.
A test checks this rule and a second test checks that no query is in two splits.
`psr prepare` stops when the counts differ from the esci-data README by more than the SPEC
tolerance. It also writes `reports/data_stats.json`, and `docs/data_card.md` is rendered from that
file, so the card cannot drift from the report.
The test fixture (`tests/fixtures/esci_sample.parquet`, `200` queries, text cut to `300`
characters) is sampled with seed 0 from train, val and test in proportion per locale. It has
validation queries so the LTR smoke run can use them.

## Evidence
`reports/data_stats.json` → `totals`: us 29,844 queries and 601,354 judgements; es 8,049 queries
and 218,774 judgements. Both equal the README counts that `SPEC 4.2` expects.
`reports/data_stats.json` → `counts` (queries / judgements):
- train us 18,807 / 378,691; train es 5,039 / 136,879
- val us 2,081 / 40,962; val es 593 / 16,012
- test us 8,956 / 181,701; test es 2,417 / 65,883

`reports/data_stats.json` → `n_products`: us 482,105 and es 167,761 unique products.
`reports/data_stats.json` → `issues`: empty titles 0; duplicate (query, product) pairs 0; query
texts in two splits 0; empty brands 35,643; empty descriptions 306,846; bullet text over `2000`
characters 10,555.

## Limits
- Two locales, one of them English. Nothing here says how the systems behave in other languages.
- Only the judged candidates are in the data. A re-ranking score on about the same short lists
  says little about ranking a whole catalogue; `serving-on-lambda.md` covers that gap.
- Labels are human but not perfect. The judge study found cases that look like label errors.
- The split follows the official train/test boundary. Validation is a hash of the train queries,
  so it is a random-looking subset, not a time-based or catalogue-based holdout.
- Long bullets and empty descriptions are kept as they are; no cleaning beyond HTML and whitespace.
