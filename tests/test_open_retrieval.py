import numpy as np
import pandas as pd
import pytest

from product_search_ranker.evaluate import open_retrieval as ort


def table():
    # product ids and scores are chosen so the order within each query is p1, p2, ...
    rows = []
    for q, labels in {
        "q1": ["E", None, "S", "I", "C", "E"],  # rank-6 E is outside the top 5
        "q2": [None, "E", "I"],
        "q3": ["I", "I", "I", "I", "I", "E"],
    }.items():
        for i, label in enumerate(labels):
            rows.append((q, f"p{i + 1}", label, -float(i)))
    df = pd.DataFrame(rows, columns=["query_id", "product_id", "label", "score"])
    return df.drop(columns="score"), df.score.to_numpy()


def shares():
    df, scores = table()
    order = df.sample(frac=1, random_state=0).index  # input order must not matter
    return ort.slot_shares(ort.rank(df.loc[order], scores[order]))


# Worked by hand, k=5:
# q1 top5 = E, none, S, I, C -> exact .2, sub_comp .4, irrelevant .2, unjudged .2, top1_exact 1
# q2 3 slots = none, E, I    -> exact 1/3, sub_comp 0, irrelevant 1/3, unjudged 1/3, top1_exact 0,
#                                top1_unjudged 1 (the only query whose top-1 nobody judged)
# q3 top5 = I x5 (E at rank 6 ignored) -> irrelevant 1, all others 0
# means: exact (.2+1/3+0)/3, sub_comp .4/3, irrelevant (.2+1/3+1)/3, unjudged (.2+1/3)/3, top1 1/3
def test_slot_shares_by_hand():
    s = shares()
    assert list(s.index) == ["q1", "q2", "q3"]
    want = {
        "q1": [0.2, 0.4, 0.2, 0.2, 1.0, 0.0],
        "q2": [1 / 3, 0.0, 1 / 3, 1 / 3, 0.0, 1.0],
        "q3": [0.0, 0.0, 1.0, 0.0, 0.0, 0.0],
    }
    for q, row in want.items():
        assert s.loc[q, ort.COLUMNS].to_numpy() == pytest.approx(row)


def test_rank_ties_by_product_id():
    df = pd.DataFrame({"query_id": ["q"] * 3, "product_id": ["b", "c", "a"], "label": [None] * 3})
    r = ort.rank(df, [1.0, 1.0, 1.0])
    assert dict(zip(r.product_id, r["rank"], strict=True)) == {"a": 1, "b": 2, "c": 3}
    assert r["rank"].dtype.kind == "i"


def test_summarize_means():
    m = ort.summarize(shares())
    assert m["n_queries"] == 3
    assert m["exact"]["mean"] == pytest.approx((0.2 + 1 / 3) / 3, abs=1e-4)
    assert m["sub_comp"]["mean"] == pytest.approx(0.4 / 3, abs=1e-4)
    assert m["irrelevant"]["mean"] == pytest.approx((0.2 + 1 / 3 + 1) / 3, abs=1e-4)
    assert m["unjudged"]["mean"] == pytest.approx((0.2 + 1 / 3) / 3, abs=1e-4)
    assert m["top1_exact"]["mean"] == pytest.approx(1 / 3, abs=1e-4)
    lo, hi = m["exact"]["ci95"]
    assert lo <= m["exact"]["mean"] <= hi


def test_compare_self_and_mismatch():
    s = shares()
    c = ort.compare(s, s)
    assert c["n_queries"] == 3
    assert all(c[col]["delta"] == 0 and c[col]["ci95"] == [0, 0] for col in ort.COLUMNS)
    with pytest.raises(ValueError):
        ort.compare(s, s.iloc[:2])


def test_unknown_label_raises():
    df = pd.DataFrame({"query_id": ["q"], "product_id": ["a"], "label": ["X"]})
    with pytest.raises(ValueError):
        ort.slot_shares(ort.rank(df, np.array([1.0])))
