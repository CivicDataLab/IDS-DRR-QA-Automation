"""
IDS-DRR data API cross-query consistency: the map, table, ranking, side pane and trend queries must show the
same number for the same geography, indicator and period, and nothing outside the requested module.
Read-only GraphQL against IDS_DRR_BACKEND_GRAPHQL_URL; runs on preview and prod (visible states only).
"""

import pytest

from utils import drr_data as d
from utils.cov_data import KEYS, SM, cases, ctx, q, run

pytestmark = pytest.mark.drr_data


def leaf(s, module, periods):
    """A leaf indicator whose newest and oldest values differ, so a query on the wrong period shows."""
    for slug in [n["slug"] for r in d.served_tree(s["code"], module) for p in r["children"] for n in p["children"]]:
        new, old = (d.served_values(s["code"], module, slug, p) for p in (periods[0], periods[-1]))
        if all(any(v is not None for v in x.values()) for x in (new, old)) and new != old:
            return slug
    pytest.skip(f"{s['slug']}/{module}: no leaf indicator changes between {periods[-1]} and {periods[0]}")


def values(rows, slug, key):
    """{geo code: float} from view/table rows, rows without a value dropped."""
    out = {r[key]: d.num((r.get(slug) or {}).get("value")) for r in rows if key in r}
    return {k: v for k, v in out.items() if v is not None}


def feature_values(fc, slug):
    out = {f["properties"]["code"]: d.num(f["properties"].get(slug)) for f in fc["features"]}
    return {k: v for k, v in out.items() if v is not None}


def child_key(s):
    return s["child_type"].lower().replace(" ", "-") + "-code"


PICKS = ["root-latest", "leaf-latest", "leaf-oldest"]


def pick(key, module, which):
    s, root, periods = ctx(key, module)
    slug = root if which.startswith("root") else leaf(s, module, periods)
    return s, slug, periods[0] if which.endswith("latest") else periods[-1]


@pytest.mark.parametrize("which", PICKS)
@pytest.mark.parametrize("key,module", cases(SM))
def test_district_value_is_the_same_in_ranking_table_map_pane_and_trend(key, module, which):
    s, slug, p = pick(key, module, which)
    code = s["code"]
    ranking = values(run(q("districtViewData", slug, module, p, code))[0]["districtViewData"], slug, "district-code")
    assert ranking, f"{slug}@{p}: no district values"

    table_rows = run(q("tableData", slug, module, p, code))[0]["tableData"]
    assert values(table_rows, slug, "district-code") == ranking, "table != ranking"
    assert all(next(iter(r)) == slug for r in table_rows), "table rows do not lead with the selected indicator"

    assert feature_values(run(q("districtMapData", slug, module, p, code))[0]["districtMapData"], slug) == ranking, "map != ranking"

    trend = run(q("getTimeTrends", slug, module, p, code, extra=',period:"3M"'))[0]["getTimeTrends"][slug][p]
    assert all(str(r.get("district-code") or r.get(child_key(s)) or "").startswith(code + "-") for r in trend), "trend row outside the state"
    assert {r["district-code"]: float(r[slug]) for r in trend if "district-code" in r and r[slug] is not None} == ranking, "trend != ranking"

    picks = sorted(ranking)[:: max(1, len(ranking) // 3)][:3]
    pane = {dc: values(run(q("districtViewData", slug, module, p, dc))[0]["districtViewData"], slug, "district-code").get(dc) for dc in picks}
    assert pane == {dc: ranking[dc] for dc in picks}, "side pane != ranking"

    two = run('{ tableData(indcFilter:{slug:"%s",module:"%s"}, dataFilter:{dataPeriod:"%s"}, geoFilter:{code:["%s","%s"]}) }' % (slug, module, p, *picks[:2]))[0]["tableData"]
    assert {r["type"] for r in two} == {"DISTRICT"} and values(two, slug, "district-code") == {dc: ranking[dc] for dc in picks[:2]}, "two-district table"


@pytest.mark.parametrize("which", PICKS[:2])
@pytest.mark.parametrize("key,module", cases([sm for sm in SM if sm[1] == "flood"]))  # heat is district-level only
def test_child_value_is_the_same_in_map_table_pane_and_child_view(key, module, which):
    s, slug, p = pick(key, module, which)
    ck = child_key(s)
    fc = run(q("revCircleMapData", slug, module, p, s["code"]))[0]["revCircleMapData"]
    parent = {f["properties"]["code"]: f["properties"].get("district-code") for f in fc["features"]}
    checked = 0
    for dc in [r["code"] for r in d.served_geo(s["code"], "district")][:2]:
        table = values(run(q("tableData", slug, module, p, dc))[0]["tableData"], slug, ck)
        if not table:
            continue
        mapped = {k: v for k, v in feature_values(fc, slug).items() if parent[k] == dc}
        assert mapped == table, f"{dc}: child map != table"
        assert values(run(q("districtViewData", slug, module, p, dc))[0]["districtViewData"], slug, ck) == table, f"{dc}: pane != table"
        for c in sorted(table)[:2]:
            assert values(run(q("revCircleViewData", slug, module, p, c))[0]["revCircleViewData"], slug, ck) == {c: table[c]}, f"{c}: child view != table"
        checked += 1
    assert checked, f"{slug}@{p}: no district has child values"


@pytest.mark.parametrize("key", cases(KEYS))
def test_map_feature_bounds_sit_inside_the_state_and_children_name_their_district(key):
    s = d.served_state(key)
    bounds = {x["code"]: x["bounds"] for x in d.gql("{ getStates { code bounds } }")["data"]["getStates"]}
    (south, west), (north, east) = bounds[s["code"]]
    eps = 1e-6
    for op in ("districtMapData", "revCircleMapData"):
        fc = run(q(op, "risk-score", "flood", s["latest_time_period"], s["code"]))[0][op]
        assert fc["features"], op
        for f in fc["features"]:
            (s2, w2), (n2, e2) = f["properties"]["bounds"]
            assert s2 < n2 and w2 < e2, (op, f["properties"]["code"], "bounds not [[S,W],[N,E]]")
            assert south - eps <= s2 and n2 <= north + eps and west - eps <= w2 and e2 <= east + eps, (op, f["properties"]["code"])
        kids = fc
    assert {(f["properties"]["code"], f["properties"].get("district-code")) for f in kids["features"]} == set(d.served_child_codes(s["code"], s["child_type"]))


@pytest.mark.parametrize("key,module", cases(SM))
def test_indicator_is_invisible_under_the_wrong_module(key, module):
    s, slug, periods = ctx(key, module)
    wrong = "heat" if module == "flood" else "flood"
    if slug in {i["slug"] for i in d.served_module_indicators(s["code"], wrong)}:
        pytest.skip(f"{slug} is served in both modules")
    p, code = periods[0], s["code"]
    child = d.served_child_codes(code, s["child_type"])[0][0]

    def served(mod):
        dvd = values(run(q("districtViewData", slug, mod, p, code))[0]["districtViewData"], slug, "district-code")
        table = values(run(q("tableData", slug, mod, p, code))[0]["tableData"], slug, "district-code")
        dmap = feature_values(run(q("districtMapData", slug, mod, p, code))[0]["districtMapData"], slug)
        trend = run(q("getTimeTrends", slug, mod, p, code, extra=',period:"3M"'))[0]["getTimeTrends"][slug][p]
        out = {"districtViewData": dvd, "tableData": table, "districtMapData": dmap, "getTimeTrends": trend}
        if module == "flood":  # heat has no child data, so only flood has a child-level control
            out["revCircleMapData"] = feature_values(run(q("revCircleMapData", slug, mod, p, code))[0]["revCircleMapData"], slug)
            out["revCircleViewData"] = run(q("revCircleViewData", slug, mod, p, child))[0]["revCircleViewData"]
        return out

    assert all(served(module).values()), f"control: {slug} has no {module} values at {p}"
    leaked = {k: len(v) for k, v in served(wrong).items() if v}
    assert not leaked, f"{module} indicator {slug} served under module {wrong}: {leaked}"


@pytest.mark.xfail(strict=True, reason="DRR-API: hidden indicator topsis-score is served by the map and trend queries (no is_visible filter)")
@pytest.mark.parametrize("op", ["districtMapData", "revCircleMapData", "getTimeTrends"])
def test_hidden_indicator_is_not_served_by_map_or_trend(op):
    s = d.served_state("assam")
    p = d.served_periods(s["code"], "flood")[0]
    assert not d.served_values(s["code"], "flood", "topsis-score", p), "control: districtViewData serves the hidden indicator"
    data = run(q(op, "topsis-score", "flood", p, s["code"], extra=',period:"3M"' if op == "getTimeTrends" else ""))[0][op]
    got = data["topsis-score"][p] if op == "getTimeTrends" else feature_values(data, "topsis-score")
    assert not got, f"{op} serves {len(got)} values of the hidden indicator"


@pytest.mark.parametrize("key,module", cases(SM))
def test_trend_window_at_oldest_period_pads_earlier_months_and_future_is_empty(key, module):
    s, slug, periods = ctx(key, module)
    oldest = periods[-1]
    data, err = run(q("getTimeTrends", slug, module, oldest, s["code"], extra=',period:"1Y"'))
    assert not err, err
    series = data["getTimeTrends"][slug]
    assert len(series) == 13 and max(series) == oldest, sorted(series)
    assert series[oldest], f"no rows at the oldest served period {oldest}"
    assert all(rows == [] for k, rows in series.items() if k < oldest), "rows before the first served period"

    future = run(q("getTimeTrends", slug, module, "2099_12", s["code"], extra=',period:"3M"'))
    assert not future[1], future[1]
    assert sorted(future[0]["getTimeTrends"][slug]) == ["2099_09", "2099_10", "2099_11", "2099_12"]
    assert all(rows == [] for rows in future[0]["getTimeTrends"][slug].values())


@pytest.mark.negative
@pytest.mark.xfail(strict=True, reason="DRR-API: omitting the nullable geoFilter leaks a Python AttributeError message")
@pytest.mark.parametrize("op", ["districtMapData", "revCircleMapData", "revCircleViewData"])
def test_omitted_geo_filter_is_a_clean_error(op):
    s = d.served_states()[0]
    data, err = run('{ %s(indcFilter:{slug:"risk-score",module:"flood"}, dataFilter:{dataPeriod:"%s"}) }' % (op, s["latest_time_period"]))
    msg = str(err or "")
    assert "NoneType" not in msg and "attribute" not in msg, msg[:200]
