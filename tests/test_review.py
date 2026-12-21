"""Chunk R measurements (`psr review`)."""

import json
import shutil

import pytest

from product_search_ranker.cli import main
from product_search_ranker.evaluate import review
from product_search_ranker.rank import ltr
from product_search_ranker.retrieval import dense

from .conftest import FIXTURE, fake_encode


def test_write_block_replaces_one_block_and_keeps_the_others(tmp_path, monkeypatch):
    path = tmp_path / "review.json"
    monkeypatch.setattr(review, "report_path", lambda fixtures=False: path)
    review.write_block("benchmark", {"x": 1})
    review.write_block("skew", {"y": 2})
    review.write_block("benchmark", {"x": 3})
    report = json.loads(path.read_text())
    assert report["benchmark"]["x"] == 3 and report["skew"]["y"] == 2
    assert {"updated", "git_sha"} <= set(report["benchmark"])


@pytest.fixture(scope="module")
def whole_catalogue_demo(tmp_path_factory):
    """A demo index of every fixture product: no sample, so no train/serve skew at all."""
    root = tmp_path_factory.mktemp("home")
    (root / "tests" / "fixtures").mkdir(parents=True)
    shutil.copy(FIXTURE, root / "tests" / "fixtures" / FIXTURE.name)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("PSR_HOME", str(root))
        mp.setattr(dense, "encode", fake_encode)
        main(["--fixtures", "prepare"])
        main(["--fixtures", "train"])
        main(["--fixtures", "build-demo", "--n-products", "100000"])
        main(["--fixtures", "features", "--open"])
        ltr.train(fixtures=True, name="ltr_open")
        yield


def test_skew_is_nil_when_the_demo_holds_the_whole_catalogue(whole_catalogue_demo):
    s = json.loads(review.skew(fixtures=True).read_text())["skew"]
    assert s["n_queries"] > 0 and s["n_rebuilt_features_mismatch"] == 0
    for name, f in s["bm25_demo_vs_full_index"]["features"].items():
        assert f["n_queries"] == 0 or f["spearman_median"] == pytest.approx(1.0), name
    assert s["bm25_demo_vs_full_index"]["features"]["bm25_all"]["n_queries"] > 0
    assert s["ltr_top5_overlap_full_bm25"]["mean"] == 1.0
    # Same candidates and models, so setting (b) on the demo equals the full-index open table.
    assert s["setting_b_on_demo"]["systems"] == s["setting_b_full_index_same_queries"]["systems"]


def test_cost_of_a_demo_that_is_the_whole_catalogue_matches_the_full_index(
    whole_catalogue_demo, monkeypatch
):
    monkeypatch.setattr(review, "_image_mb", lambda: (1000.0, None))
    c = json.loads(review.cost(fixtures=True).read_text())["cost"]
    assert c["retrieval_ms"]["demo"]["n_products"] == c["retrieval_ms"]["full"]["n_products"]
    assert c["retrieval_ms"]["full"]["n_queries"] > 0
    assert c["disk_mb"]["demo_index"] > 0 and c["load_total"]["full"]["load_s"] > 0
    est = (
        1000.0
        - c["disk_mb"]["demo_index"]
        + sum(c["disk_mb"][k] for k in ("full_bm25", "full_dense", "full_products"))
    )
    assert c["image"]["full_catalogue_image_mb_estimate"] == pytest.approx(est, abs=0.11)


def test_attribute_gives_one_cause_per_irrelevant_slot():
    import pandas as pd

    slots = pd.DataFrame(
        [
            # query 1: "e1" is an E among the candidates; bm25 shows it, ltr leaves it out.
            (1, "bm25", "e1", "E"), (1, "bm25", "x1", "I"),
            (1, "ltr", "x1", "I"), (1, "ltr", "s1", "S"),
            # query 2: no E among candidates, one outside them (probe): retrieval.
            (2, "ltr", "x2", "I"),
            # query 3: no E anywhere: coverage.
            (3, "ltr", "x3", "I"), (3, "ltr", "c3", "C"),
        ],
        columns=["id", "system", "product_id", "label_judge"],
    )  # fmt: skip
    causes = review.attribute(slots, {1: {"e1"}, 2: set(), 3: set()}, {2: {"p2"}})
    assert causes.tolist() == [
        None, "coverage", "ranking", None, "retrieval", "coverage", None,
    ]  # fmt: skip


def test_audit_labels_every_shown_slot_and_resumes_from_its_cache(
    whole_catalogue_demo, tmp_path, monkeypatch
):
    import pandas as pd

    from product_search_ranker import config
    from product_search_ranker.judge import judge

    queries = tmp_path / "queries.csv"
    queries.write_text(
        "id,group,locale,query\n1,common,us,usb cable\n2,spanish,es,funda movil\n3,common,us,the\n"
    )
    monkeypatch.setattr(review, "queries_path", lambda: queries)
    calls, given = [], {}

    def fake_judge(rows, provider=None, model=None, record=False):
        # E, S, C, I in turn down the sorted product ids (so every system's top 5 gets a mix);
        # query 1's reply leaves out every third product, which makes those slots missing.
        qid = int(rows.query_id.iloc[0])
        calls.append(qid)
        ids = sorted(rows.product_id)
        labels = {p: "ESCI"[i % 4] for i, p in enumerate(ids)}
        gone = ids[1::3] if qid == 1 else []
        for p in gone:
            del labels[p]
        given.update({(qid, p): lab for p, lab in labels.items()})
        return {"query_id": qid, "labels": labels, "missing": gone}

    monkeypatch.setattr(judge, "judge_query", fake_judge)
    a = json.loads(review.audit(fixtures=True).read_text())["audit"]
    slots = pd.read_parquet(config.eval_reports_dir(True) / "review_queries.parquet")
    assert slots.groupby(["id", "system"]).size().max() <= 5
    assert a["queries_asked_this_run"] == len(calls) > 0

    # A slot whose product the judge left out has no label; it is counted, not read as I.
    absent = slots[
        [(int(i), p) not in given for i, p in zip(slots.id, slots.product_id, strict=True)]
    ]
    assert len(absent) > 0 and absent.id.eq(1).all() and absent.label_judge.isna().all()
    assert a["n_missing_labels"] == len(absent) and not a["complete"]
    for name in review.AUDIT_SYSTEMS:
        mine = slots[slots.system == name]
        got = [given.get((int(i), p)) for i, p in zip(mine.id, mine.product_id, strict=True)]
        labelled = [g for g in got if g]
        s = a["systems"][name]
        assert s["slots"] == len(mine) and s["unlabelled_slots"] == got.count(None)
        for lab in "ESCI":
            assert s["label_share"][lab] == round(labelled.count(lab) / len(labelled), 4)

    assert any(
        len({k for k, v in a["systems"][n]["label_share"].items() if v}) > 1
        for n in review.AUDIT_SYSTEMS
    )

    # The incomplete query is asked again on the next run; the complete ones are not.
    n = len(calls)
    again = json.loads(review.audit(fixtures=True).read_text())["audit"]
    assert calls[n:] == [1] and again["queries_asked_this_run"] == 1


def test_live_probes_and_local_concurrency_pass_on_the_fixture_app(
    whole_catalogue_demo, monkeypatch
):
    from fastapi.testclient import TestClient

    from product_search_ranker.serve import app as api

    monkeypatch.setenv("PSR_DATA_MODE", "fixtures")
    api.reset_index()
    client = TestClient(api.app)

    def fetch(method, path):
        r = client.request(method, path)
        return r.status_code, {k.lower() for k in r.headers}

    try:
        path = review.live(fixtures=True, fetch=fetch, n_clients=4, n_per_client=10)
    finally:
        api.reset_index()
    lv = json.loads(path.read_text())["live"]
    assert lv["n_probes"] == len(review.PROBES) and lv["n_probes_failed"] == 0, lv["probes"]
    c = lv["local_concurrency"]
    assert c["n_requests"] == 40 and c["n_5xx"] == 0 and c["n_other_errors"] == 0
    assert 0 < c["p50_ms"] <= c["p95_ms"]
