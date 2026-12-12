"""
IDS-DRR data and data-model checks: what the backend serves vs the source data on GitHub.

Source = CivicDataLab/ids-drr-india-plugin (config.toml, indicators/<module>/<state>_indicators.csv,
data/<module>/<state>_data.csv, geography/*.geojson, data/heat/raster). It is fetched at test time
(see utils/drr_data.py) and the tests skip with a reason when GitHub is unreachable. Served = the
IDS-DRR backend GraphQL API (IDS_DRR_BACKEND_GRAPHQL_URL). Everything is read-only.

Known data defects are written for the CORRECT behaviour and carry a strict xfail with the reason
"DRR-DATA: <title>"; they turn into a failure (XPASS) the moment the data is fixed, so remove the
mark then.

Run (serially):
    pytest tests/test_drr_data.py -m drr_data -v
"""

import os
import re

import pytest
import requests

from config.config import Config
from utils import drr_data as d

pytestmark = pytest.mark.drr_data

STATES = list(d.MODULES)
SM = [(s, m) for s, mods in d.MODULES.items() for m in mods]
ID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
UNSET = object()


def xf(title):
    return pytest.mark.xfail(strict=True, reason=f"DRR-DATA: {title}")


def cases(items, defects=None):
    """Parametrize helper: items are states or (state, module); defects maps item -> xfail title."""
    defects = defects or {}
    out = []
    for it in items:
        marks = [xf(defects[it])] if it in defects else []
        out.append(pytest.param(*(it if isinstance(it, tuple) else (it,)), id="-".join(it) if isinstance(it, tuple) else it, marks=marks))
    return out


def code(state):
    return d.served_state(state)["code"]


# ---------------------------------------------------------------- states, modules, names

def test_served_states_are_exactly_the_configured_states():
    assert {s["slug"] for s in d.served_states()} == {k.replace("_", "-") for k in STATES if Config.state_is_visible(k)}
    assert set(STATES) == {s["name"].lower().replace(" ", "_") for s in d.source_config()["states"] if not s.get("hidden")}


@pytest.mark.parametrize("state", cases(STATES, {
    "himachal_pradesh": "served state name casing differs from config",
    "uttar_pradesh": "served state name casing differs from config",
}))
def test_state_name_matches_config_casing(state):
    assert d.served_state(state)["name"] == d.state_config(state)["name"]


@pytest.mark.parametrize("state", STATES)
def test_state_code_and_geography_prefix(state):
    s = d.served_state(state)
    districts, _, _ = d.source_geo(state)
    assert s["code"] and s["code"].isdigit()
    assert {c.split("-")[0] for c in districts} == {s["code"]}


@pytest.mark.parametrize("state", STATES)
def test_served_modules_equal_configured_modules(state):
    assert d.served_state(state)["modules"] == d.MODULES[state]
    assert [m["module"] for m in d.state_config(state)["modules"]] == d.MODULES[state]


@pytest.mark.parametrize("state", STATES)
def test_state_resource_id_is_uuid_and_resolves_on_dataspace(state):
    rid = d.served_state(state)["resource_id"]
    assert ID_RE.match(rid), rid
    # prod serves prod DataSpace resource ids; preview serves dev ones
    api = Config.DATASPACE_PROD_API_URL if os.getenv("TARGET_ENV") == "prod" else Config.DATASPACE_DEV_API_URL
    base = api.rsplit("/api/", 1)[0]
    try:
        r = requests.post(f"{base}/api/generate-dynamic-chart/{rid}", json={}, timeout=Config.HTTP_TIMEOUT)
    except requests.RequestException as exc:
        pytest.fail(f"DataSpace unreachable: {type(exc).__name__}: {exc}")
    assert r.status_code != 404, f"resource {rid} not found on the DataSpace ({base})"


def test_state_resource_ids_are_distinct_and_override_placeholders():
    ids = [d.served_state(s)["resource_id"] for s in STATES]
    assert len(set(ids)) == len(ids)
    for s in STATES:
        cfg = d.state_config(s)["resource_id"]
        if not ID_RE.match(cfg):
            assert ID_RE.match(d.served_state(s)["resource_id"]), f"{s}: config id {cfg!r} not overridden"


# ---------------------------------------------------------------- geography

@pytest.mark.parametrize("state", STATES)
def test_district_geography_matches_source(state):
    districts, _, _ = d.source_geo(state)
    served = d.served_geo(code(state), "DISTRICT")
    assert len(districts) == len(set(districts)), "duplicate district codes in source"
    assert sorted(x["code"] for x in served) == sorted(districts)
    assert len({x["district"] for x in served}) == len(served)


@pytest.mark.parametrize("state", STATES)
def test_child_type_matches_config(state):
    _, _, child_type = d.source_geo(state)
    assert d.served_state(state)["child_type"] == child_type
    assert d.served_geo(code(state), child_type), "no child geographies served"


@pytest.mark.parametrize("state", cases(STATES, {"uttar_pradesh": "UP duplicate sub-district code in source geography"}))
def test_source_child_codes_are_unique(state):
    _, child, _ = d.source_geo(state)
    dupes = sorted({c for c in child if child.count(c) > 1})
    assert not dupes, f"duplicate child codes {dupes}"


@pytest.mark.parametrize("state", cases(STATES, {"uttar_pradesh": "UP duplicate sub-district code in source geography"}))
def test_served_child_count_equals_source_features(state):
    _, child, child_type = d.source_geo(state)
    assert len(d.served_child_codes(code(state), child_type)) == len(child)


@pytest.mark.parametrize("state", STATES)
def test_child_codes_match_source_unique_codes_and_parent_districts(state):
    districts, child, child_type = d.source_geo(state)
    served = d.served_child_codes(code(state), child_type)
    assert len({c for c, _ in served}) == len(served), "duplicate served child codes"
    assert {c for c, _ in served} == set(child)
    for c, parent in served:
        assert parent in districts and c.startswith(parent + "-"), (c, parent)


# ---------------------------------------------------------------- indicator set, fields, hierarchy, order

@pytest.mark.parametrize("state,module", SM)
def test_served_visible_indicators_equal_source_visible_set(state, module):
    served = [i["slug"] for i in d.served_module_indicators(code(state), module)]
    src = [r["slug"] for r in d.source_visible(state, module)]
    assert len(served) == len(set(served)), "duplicate slug within module"
    assert set(served) == set(src), (sorted(set(src) - set(served)), sorted(set(served) - set(src)))
    assert served == src, "served order differs from CSV order"


@pytest.mark.parametrize("state,module", SM)
def test_topsis_score_is_whitelisted_but_never_served(state, module):
    assert "topsis-score" in d.source_config()["whitelist_indicators"]
    assert "topsis-score" not in {i["slug"] for i in d.served_module_indicators(code(state), module)}
    assert all(not r["visible"] for r in d.source_indicators(state, module) if r["slug"] == "topsis-score")


@pytest.mark.parametrize("state,module", SM)
def test_indicator_fields_match_source(state, module):
    served = {i["slug"]: i for i in d.served_module_indicators(code(state), module)}
    bad = []
    for r in d.source_visible(state, module):
        s = served.get(r["slug"])
        if not s:
            continue
        link = (r.get("IDS_dataSpace") or "").strip() or None
        exp = {
            "name": r["indicatorTitle"].strip(),
            "data_source": r["datasource"].strip() or UNSET,
            "long_description": r["indicatorDescription"].strip()[:500] or UNSET,
            "IDS_dataSpace": link,
            "is_raster_available": (r.get("isRasterAvailable") or "n").strip().lower() == "y",
        }
        if (r["unit"] or "").strip():
            exp["unit__name"] = r["unit"].strip().lower()
        bad += [(r["slug"], k, v, s[k]) for k, v in exp.items() if v is not UNSET and (s[k] or None) != (v or None)]
    assert not bad, bad[:5]


@pytest.mark.parametrize("state,module", SM)
def test_indicator_model_constraints(state, module):
    inds = d.served_module_indicators(code(state), module)
    assert inds
    for i in inds:
        assert re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", i["slug"]), i["slug"]
        assert i["name"].strip() and len(i["name"]) <= 100, i["slug"]
        assert len(i["long_description"] or "") <= 500 and len(i["short_description"] or "") <= 150, i["slug"]
        assert i["module"] == module


@pytest.mark.parametrize("state,module", SM)
def test_only_heat_indicators_can_be_raster(state, module):
    raster = {i["slug"] for i in d.served_module_indicators(code(state), module) if i["is_raster_available"]}
    if module == "flood":
        assert not raster
    else:
        src = {r["slug"] for r in d.source_visible(state, module) if (r.get("isRasterAvailable") or "").lower() == "y"}
        assert raster == src


@pytest.mark.parametrize("state,module", SM)
def test_hierarchy_matches_source_parents(state, module):
    src = d.source_visible(state, module)
    title_to_slug = {r["indicatorTitle"].strip(): r["slug"] for r in src}
    expected = {r["slug"]: title_to_slug.get((r["parent"] or "").strip()) for r in src}
    got = {}

    def walk(nodes, parent):
        for n in nodes:
            assert n["slug"] not in got, f"{n['slug']} appears twice in the tree"
            got[n["slug"]] = parent
            walk(n.get("children") or [], n["slug"])

    walk(d.served_tree(code(state), module), None)
    assert got == expected


# ---------------------------------------------------------------- units, descriptions, dataset links

@pytest.mark.parametrize("state,module", cases(SM, {
    ("assam", "flood"): "visible indicators with a blank unit",
    ("himachal_pradesh", "flood"): "visible indicators with a blank unit",
    ("odisha", "flood"): "visible indicators with a blank unit",
}))
def test_every_visible_indicator_has_a_unit(state, module):
    blank = [i["slug"] for i in d.served_module_indicators(code(state), module) if not (i["unit__name"] or "").strip()]
    assert not blank, blank


NAN_LEAK = "blank data_source/description served as the literal 'nan'"


# Prod still serves one Assam flood data_source as "nan" until the plugin's staging data is promoted.
@pytest.mark.parametrize("state,module", cases(SM, {("assam", "flood"): NAN_LEAK} if os.getenv("TARGET_ENV") == "prod" else {}))
def test_no_served_indicator_field_is_the_literal_nan(state, module):
    bad = [(i["slug"], k) for i in d.served_module_indicators(code(state), module) for k, v in i.items() if isinstance(v, str) and v.strip().lower() in ("nan", "none")]
    assert not bad, bad[:5]


BLANK_SOURCE = "indicators served with a blank data_source (IDS-DRR-Data-Management#129)"


@pytest.mark.parametrize("state,module", cases(SM, {sm: BLANK_SOURCE for sm in [
    ("assam", "flood"), ("assam", "heat"), ("himachal_pradesh", "flood"),
    ("odisha", "flood"), ("odisha", "heat"), ("uttar_pradesh", "flood")]}))
def test_every_visible_indicator_has_a_data_source(state, module):
    blank = [i["slug"] for i in d.served_module_indicators(code(state), module) if not (i["data_source"] or "").strip()]
    assert not blank, blank


@pytest.mark.parametrize("state,module", cases(SM, {
    ("himachal_pradesh", "flood"): "9 HP flood indicators have no description (ids-drr-india-plugin#67)"}))
def test_every_visible_indicator_has_a_description(state, module):
    blank = [i["slug"] for i in d.served_module_indicators(code(state), module) if not (i["long_description"] or "").strip()]
    assert not blank, blank


@pytest.mark.parametrize("state", cases(STATES, {"himachal_pradesh": "Himachal Pradesh has no dataset links"}))
def test_state_has_dataset_links_and_they_are_urls(state):
    links = [i["IDS_dataSpace"] for i in d.served_indicators(code(state)) if i["IDS_dataSpace"]]
    assert links, "no visible indicator links to a DataSpace dataset"
    assert all(re.match(r"^https?://\S+$", l) for l in links), links


# ---------------------------------------------------------------- time periods

@pytest.mark.parametrize("state,module", SM)
def test_time_periods_match_source(state, module):
    periods = d.served_periods(code(state), module)
    src = d.source_data(state, module)
    assert periods == sorted(periods, reverse=True) and len(set(periods)) == len(periods)
    assert all(re.fullmatch(r"\d{4}_(0[1-9]|1[0-2])", p) for p in periods)
    assert set(periods) == src["periods"]
    assert periods[0] == src["latest"]


@pytest.mark.parametrize("state", STATES)
def test_get_states_periods_agree_with_flood_periods(state):
    s = d.served_state(state)
    assert s["time_periods"] == d.served_periods(s["code"], "flood")
    assert s["latest_time_period"] == s["time_periods"][0]


@pytest.mark.parametrize("state", ["assam", "odisha"])
def test_get_states_heat_module_periods(state):
    d.served_state(state)  # skips a state hidden on this environment
    heat = next(s for s in d.gql('{ getStates(module:"heat"){ slug time_periods latest_time_period } }')["data"]["getStates"] if s["slug"] == state)
    assert heat["time_periods"] == d.served_periods(code(state), "heat")
    assert heat["latest_time_period"] == heat["time_periods"][0]


@pytest.mark.parametrize("state", cases(["assam", "odisha"], {"assam": "heat data is behind flood"}))
def test_heat_is_as_fresh_as_flood(state):
    assert d.served_periods(code(state), "heat")[0] == d.served_periods(code(state), "flood")[0]


@pytest.mark.parametrize("state", cases(STATES, {"uttar_pradesh": "UP flood history starts 2025_04, not 2021_04"}))
def test_flood_history_starts_with_the_other_states(state):
    earliest = {s: d.served_periods(code(s), "flood")[-1] for s in STATES}
    assert earliest[state] == min(earliest.values())


# ---------------------------------------------------------------- values

@pytest.mark.parametrize("state,module", SM)
def test_latest_period_values_match_source(state, module):
    src = d.source_data(state, module)
    served = d.served_latest_values(code(state), module)
    districts = set(d.source_geo(state)[0])
    bad, checked = [], 0
    for slug, vals in served.items():
        if slug not in src["columns"]:
            continue  # visible indicator with no data column: covered by test_every_visible_indicator_has_data
        for c in districts:
            exp = d.num(src["rows"].get(c, {}).get(slug))
            got = vals.get(c)
            checked += 1
            if (exp is None) != (got is None) or (exp is not None and abs(exp - got) > 1e-6 * max(1.0, abs(exp))):
                bad.append((slug, c, exp, got))
    assert checked
    assert not bad, f"{len(bad)} of {checked}: {bad[:5]}"


@pytest.mark.parametrize("state,module", cases(SM, {
    ("assam", "flood"): "visible indicators have no data",
    ("odisha", "flood"): "visible indicators have no data",
    ("uttar_pradesh", "flood"): "visible indicators have no data",
}))
def test_every_visible_indicator_has_data_in_latest_period(state, module):
    src = d.source_data(state, module)
    has_source = lambda slug: any(d.num(r.get(slug)) is not None for r in src["rows"].values())  # any geography level
    empty = [s for s, v in d.served_latest_values(code(state), module).items() if not any(x is not None for x in v.values()) and not has_source(s)]
    assert not empty, empty


@pytest.mark.parametrize("state,module", SM)
def test_served_value_format(state, module):
    latest = d.served_periods(code(state), module)[0]
    slug = d.source_visible(state, module)[0]["slug"]
    rows = d.dvd_query(code(state), slug, latest, module)["data"]["districtViewData"]
    assert rows
    for r in rows:
        for k, v in r.items():
            if isinstance(v, dict):
                assert v["title"]
                assert v["value"] == "" or re.match(r"^-?\d+(\.\d+)?(e[+-]?\d+)?( \S.*)?$", v["value"], re.I), (k, v)


@pytest.mark.parametrize("state,module", SM)
def test_value_ranges_score_and_percent(state, module):
    unit = {i["slug"]: i["unit__name"] for i in d.served_module_indicators(code(state), module)}
    bad = []
    for slug, vals in d.served_latest_values(code(state), module).items():
        pct = re.search(r"(^|-)pct(-|$)", slug)
        for c, v in vals.items():
            if v is None:
                continue
            if unit[slug] == "score" and not 1 <= v <= 5:
                bad.append((slug, c, v, "score outside 1-5"))
            if pct and not 0 <= v <= 100:
                bad.append((slug, c, v, "percent outside 0-100"))
    assert not bad, bad[:5]


@pytest.mark.parametrize("state,module", cases(SM, {("odisha", "flood"): "Odisha runoff has negative values"}))
def test_runoff_is_never_negative(state, module):
    neg = [(s, c, v) for s, vals in d.served_latest_values(code(state), module).items() if "runoff" in s for c, v in vals.items() if v is not None and v < 0]
    assert not neg, neg[:5]


# ---------------------------------------------------------------- module scoping

@pytest.mark.parametrize("state", STATES)
def test_district_view_data_without_module_is_safe(state):
    latest = d.served_periods(code(state), "flood")[0]
    r = d.dvd_query(code(state), "risk-score", latest)
    assert "errors" not in r, r.get("errors")
    assert r["data"]["districtViewData"]


@pytest.mark.parametrize("state", cases(["assam", "odisha"], {
    "assam": "module-less districtViewData blends shared flood/heat slugs"}))
def test_shared_slugs_without_module_agree_with_flood(state):
    shared = sorted({r["slug"] for r in d.source_visible(state, "flood")} & {r["slug"] for r in d.source_visible(state, "heat")})
    assert shared
    period = d.served_periods(code(state), "heat")[0]  # newest period that exists in both modules
    bad = []
    for slug in shared:
        r = d.dvd_query(code(state), slug, period)
        if r.get("errors"):
            continue  # requiring the module is also acceptable
        got = {x["district-code"]: d.num((x.get(slug) or {}).get("value")) for x in r["data"]["districtViewData"]}
        if got != d.served_values(code(state), "flood", slug, period):
            bad.append(slug)
    assert not bad, bad


@pytest.mark.parametrize("state", ["assam", "odisha"])
def test_shared_slugs_with_heat_module_match_heat_source(state):
    shared = sorted({r["slug"] for r in d.source_visible(state, "flood")} & {r["slug"] for r in d.source_visible(state, "heat")})
    heat = d.source_data(state, "heat")
    bad = []
    for slug in shared:
        got = d.served_values(code(state), "heat", slug, heat["latest"])
        for c, v in got.items():
            exp = d.num(heat["rows"].get(c, {}).get(slug))
            if (exp is None) != (v is None) or (exp is not None and abs(exp - v) > 1e-6 * max(1.0, abs(exp))):
                bad.append((slug, c, exp, v))
    assert not bad, bad[:5]


# Prod serves plugin main; ids-drr-india-plugin#64 (new-domain links) is on staging only.
@pytest.mark.parametrize("state,module", cases(SM, {sm: "dataset links still on drr.open-contracting.in (ids-drr-india-plugin#64 not on main)"
    for sm in [("assam", "flood"), ("uttar_pradesh", "flood")]} if os.getenv("TARGET_ENV") == "prod" else {}))
def test_dataset_links_use_the_new_domain(state, module):
    """ids-drr-india-plugin#64: indicator dataset links point at drr.civicdataspace.in."""
    old = [i["slug"] for i in d.served_module_indicators(code(state), module) if "open-contracting.in" in (i["IDS_dataSpace"] or "")]
    assert not old, old[:5]


# ---------------------------------------------------------------- rasters

@pytest.mark.parametrize("state", cases(["assam", "odisha"], {
    "assam": "heat raster has a period with no data (ids-drr-india-plugin#57)",
    "odisha": "heat raster LST_ODISHA_2026_11 has no data row (ids-drr-india-plugin#66)"}))
def test_heat_rasters_match_heat_periods(state):
    assert d.source_rasters(state) == set(d.served_periods(code(state), "heat"))


# ---------------------------------------------------------------- cards

def test_hp_sdrf_tender_value_matches_source_for_shimla_and_its_tehsils():
    """ids-drr-india-plugin#15: HP 'Flood Tenders Under SDRF: Total value', Shimla district and its revenue circles (tehsils)."""
    src = d.source_slug_by_period("himachal_pradesh", "flood", "sdrf-tenders-awarded-value")
    shimla = "02-033"
    nonzero = sorted(p for p, rows in src.items() if rows.get(shimla))
    periods = ["2023_08", *nonzero[-2:]]
    bad, checked = [], 0
    for p in periods:
        got = d.served_geo_values("02", "flood", "sdrf-tenders-awarded-value", p)
        assert shimla in got, (p, list(got)[:5])
        got.update(d.served_geo_values(shimla, "flood", "sdrf-tenders-awarded-value", p, "TEHSIL"))
        for c, v in got.items():
            if c.startswith(shimla):
                exp = src[p].get(c)
                checked += 1
                if (exp is None) != (v is None) or (exp is not None and abs(exp - v) > 1e-6 * max(1.0, abs(exp))):
                    bad.append((p, c, exp, v))
    assert checked > len(periods)
    assert not bad, bad[:5]
