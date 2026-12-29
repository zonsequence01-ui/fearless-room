import hashlib
import json
from collections import Counter
from pathlib import Path

from fearless.analysis.pools import comfort_pool, pool_depth
from fearless.demo_data import generate_demo_dataset
from fearless.stats import rate
from fearless.store import Store


def test_demo_dataset_obeys_hard_fearless():
    ds = generate_demo_dataset(n_series=30)
    for s in ds["series"]:
        wins = Counter(t["team_id"] for g in s["games"] for t in g["teams"] if t["won"])
        assert s["rules"] == {"fearless": "hard", "best_of": 2 * max(wins.values()) - 1}
        seen = set()
        for g in s["games"]:
            picks = {d["champion"] for d in g["draft"] if d["kind"] == "pick"}
            assert not (picks & seen)
            seen |= picks


def test_demo_rule_metadata_does_not_change_generated_drafts():
    ds = generate_demo_dataset(seed=7, n_series=3)
    drafts = [[g["draft"] for g in s["games"]] for s in ds["series"]]
    payload = json.dumps(drafts, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(payload).hexdigest() == "8c946349e10a5539d4fd4b13775d2738144a7a7ad9bb5916a6b56986c5b1560e"


def test_static_demo_records_historical_rules():
    bundle = json.loads((Path(__file__).resolve().parent.parent / "docs/demo-bundle.json").read_text())
    for tid, rules in bundle["historical_rules"].items():
        assert len(rules) == next(t["series"] for t in bundle["teams"] if t["team_id"] == tid)
        assert len(bundle["team_series"][tid]) == len(rules)
        assert all(r["fearless"] == "hard" and r["best_of"] in (3, 5) for r in rules)
    for series in bundle["series_by_id"].values():
        assert series["rules"]["fearless"] == "hard"
        assert series["rules"]["best_of"] in (3, 5)


def test_demo_store_roles_present():
    st = Store(generate_demo_dataset(n_series=10), "demo")
    assert st.summary()["teams"] == 8
    assert all(p.get("role") for g in st.games for t in g["teams"] for p in t["players"])


def test_comfort_pool_caps_and_skips_one_offs():
    p = {"champions": [{"champion": c, "games": n} for c, n in
                       zip("ABCDEFGH", [20, 15, 10, 6, 4, 3, 2, 1])]}
    cp = comfort_pool(p)
    assert 3 <= len(cp) <= 6
    assert all(c["games"] >= 2 for c in cp)


def test_pool_depth_levels():
    pools = [{"player_id": "p", "player": "P", "role": "mid",
              "champions": [{"champion": c, "games": n, "share": 0.2} for c, n in zip("ABCDE", [9, 8, 7, 6, 5])]}]
    full = pool_depth(pools, set())[0]
    assert full["level"] == "ok"
    none_left = pool_depth(pools, {str(c["champion"]) for c in pools[0]["champions"]})[0]
    assert none_left["available_count"] == 0 and none_left["level"] == "critical"


def test_rate_zero_n():
    r = rate(0, 0)
    assert r["rate"] is None and r["ci_low"] == 0.0
