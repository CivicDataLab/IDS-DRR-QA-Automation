"""
IDS-DRR data API matrix: every query the frontend issues x every served state x module x geography level
x period. Read-only GraphQL against IDS_DRR_BACKEND_GRAPHQL_URL (staging default, prod via env).

Known data defects: strict xfail "DRR-DATA: <title>".
"""

import pytest

from utils import drr_data as d
from utils.cov_data import KEYS, SM, cases, ctx, q, run

pytestmark = pytest.mark.drr_data


def districts(code):
    return d.served_geo(code, "district")


def first_district(code):
    return districts(code)[0]["code"]


@pytest.mark.parametrize("key,module", cases(SM))
def test_district_view_every_period_is_non_empty_and_sorted(key, module):
    s, slug, periods = ctx(key, module)
    bad = []
    for p in periods:
        data, err = run(q("districtViewData", slug, module, p, s["code"]))
        rows = data.get("districtViewData") or []
        vals = [d.num((r.get(slug) or {}).get("value")) for r in rows]
        vals = [v for v in vals if v is not None]
        if err or not rows or vals != sorted(vals, reverse=True):
            bad.append((p, bool(err), len(rows)))
    assert not bad, f"periods with errors/no rows/unsorted: {bad}"


@pytest.mark.parametrize("key,module", cases(SM))
def test_district_view_state_level_covers_every_district(key, module):
    s, slug, periods = ctx(key, module)
    rows = run(q("districtViewData", slug, module, periods[0], s["code"]))[0].get("districtViewData") or []
    got = {r["district-code"] for r in rows}
    want = {r["code"] for r in districts(s["code"])}
    assert got <= want
    assert len(got) >= 0.9 * len(want), f"{len(got)} of {len(want)} districts"


@pytest.mark.parametrize("key,module", cases(SM))
def test_district_view_child_level_rows_belong_to_the_district(key, module):
    s, slug, periods = ctx(key, module)
    dc = first_district(s["code"])
    rows = run(q("districtViewData", slug, module, periods[0], dc, geo_type=s["child_type"]))[0]["districtViewData"]
    assert rows, f"no {s['child_type']} rows for district {dc}"
    assert all(any(k.endswith("-code") and str(v).startswith(dc) for k, v in r.items()) for r in rows)


@pytest.mark.parametrize("key,module", cases(SM))
def test_table_data_state_is_districts_and_district_scope_adds_children(key, module):
    s, slug, periods = ctx(key, module)
    rows = run(q("tableData", slug, module, periods[0], s["code"]))[0].get("tableData") or []
    assert rows and {r["type"] for r in rows} == {"DISTRICT"}
    assert {r["district-code"].split("-")[0] for r in rows} == {s["code"]}
    dc = first_district(s["code"])
    sub = run(q("tableData", slug, module, periods[0], dc))[0]["tableData"]
    want = {"DISTRICT"} if module == "heat" else {"DISTRICT", s["child_type"]}  # heat is district-level only
    assert {r["type"] for r in sub} == want
    assert all(r.get("region-name") for r in sub)


@pytest.mark.parametrize("key,module", cases(SM))
def test_district_map_state_features_match_districts(key, module):
    s, slug, periods = ctx(key, module)
    fc = run(q("districtMapData", slug, module, periods[0], s["code"]))[0]["districtMapData"]
    assert fc["type"] == "FeatureCollection"
    assert {f["properties"]["code"] for f in fc["features"]} == {r["code"] for r in districts(s["code"])}


@pytest.mark.parametrize("key,module", cases(SM))
def test_child_map_for_state_matches_child_geography(key, module):
    s, slug, periods = ctx(key, module)
    fc = run(q("revCircleMapData", slug, module, periods[0], s["code"]))[0]["revCircleMapData"]
    got = {f["properties"]["code"] for f in fc["features"]}
    assert got == {c for c, _ in d.served_child_codes(s["code"], s["child_type"])}


@pytest.mark.parametrize("key,module", cases(SM))
def test_child_view_data_for_district(key, module):
    s, slug, periods = ctx(key, module)
    dc = first_district(s["code"])
    rows = run(q("revCircleViewData", slug, module, periods[0], dc))[0]["revCircleViewData"]
    assert rows, f"no child rows for district {dc}"


@pytest.mark.parametrize("window,count", [("3M", 4), ("1Y", 13)])
@pytest.mark.parametrize("key,module", cases(SM))
def test_time_trends_window_per_state_module(key, module, window, count):
    s, slug, periods = ctx(key, module)
    data, err = run(q("getTimeTrends", slug, module, periods[0], s["code"], extra=',period:"%s"' % window))
    assert not err, err
    series = data["getTimeTrends"][slug]
    assert len(series) == count and max(series) == periods[0]


@pytest.mark.parametrize("key", cases(KEYS))
def test_geography_levels_both_types_per_state(key):
    s = d.served_state(key)
    dist = districts(s["code"])
    kids = d.served_child_codes(s["code"], s["child_type"])
    assert dist and kids
    assert {dc for _, dc in kids} <= {r["code"] for r in dist}


@pytest.mark.parametrize("key,module", cases(SM))
def test_repeated_query_is_stable_cache_hit(key, module):
    s, slug, periods = ctx(key, module)
    query = q("districtViewData", slug, module, periods[0], s["code"])
    assert run(query) == run(query)


@pytest.mark.parametrize("key,module", cases(SM))
def test_indicator_slug_filter_returns_it_scoped_to_module(key, module):
    s, slug, _ = ctx(key, module)
    rows = d.gql('{ indicators(indcFilter:{slug:"%s",module:"%s"}, stateCode:"%s"){ slug module } }' % (slug, module, s["code"]))["data"]["indicators"]
    assert slug in {r["slug"] for r in rows}
    assert all(r["module"] == module for r in rows)
