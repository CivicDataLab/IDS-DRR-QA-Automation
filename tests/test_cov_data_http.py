"""
IDS-DRR backend REST + transport coverage: /chart-types for every configured type, raster routes for every
raster-enabled indicator of every visible state, GraphQL hostile-input handling, CORS and caching headers.
Read-only; passes or skips on prod (EXPECTED_VISIBLE_STATES / IDS_DRR_BACKEND_GRAPHQL_URL).
"""

import pytest
import requests

from config.config import Config
from utils import drr_data as d
from utils import idsdrr_backend as be
from utils.cov_data import KEYS, SM, cases, q, run

pytestmark = pytest.mark.drr_data
PNG = b"\x89PNG\r\n\x1a\n"


def _chart_types():
    try:
        return [c["chart_type"] for c in d.source_config()["chart_types"]]
    except Exception:
        return ["ASSAM_DISTRICT", "ASSAM_RC"]


@pytest.mark.parametrize("chart_type", _chart_types())
def test_every_configured_chart_type_serves_features(chart_type):
    r = be.get(f"/chart-types/{chart_type}")
    assert r.status_code == 200, r.text[:200]
    body = r.json()
    assert body["type"] == "FeatureCollection" and body["features"]
    assert all(f["properties"]["name"] for f in body["features"])


# ---------------------------------------------------------------- raster

def _raster_layers():
    out = []
    for key in KEYS:
        s = d.served_state(key)
        for i in d.served_module_indicators(s["code"], "heat") if "heat" in s["modules"] else []:
            if i["is_raster_available"]:
                out.append((key, i["slug"]))
    return out


def _layer(key, slug, period=None):
    s = d.served_state(key)
    period = period or d.served_periods(s["code"], "heat")[0]
    return s, {"module": "heat", "indicator": slug, "geography_code": s["code"], "period": period}


RASTERS = _raster_layers()


@pytest.mark.parametrize("key,slug", cases(RASTERS))
def test_raster_metadata_value_and_tile_per_state_indicator(key, slug):
    s, p = _layer(key, slug)
    m = be.get("/raster/metadata", **p)
    assert m.status_code == 200, m.text[:200]
    meta = m.json()
    west, south, east, north = meta["bounds"]
    assert west < east and south < north
    lng, lat = meta["center"]
    v = be.get("/raster/value", **p, lat=lat, lng=lng)
    assert v.status_code == 200 and "value" in v.json()
    t = be.get(f"/raster/tiles/5/24/13.png", **p)
    assert t.status_code == 200 and t.content.startswith(PNG)


@pytest.mark.parametrize("key,slug", cases(RASTERS))
def test_raster_every_period_has_metadata_or_clean_404(key, slug):
    s, p = _layer(key, slug)
    bad = []
    for per in d.served_periods(s["code"], "heat"):
        r = be.get("/raster/metadata", **{**p, "period": per})
        if r.status_code not in (200, 404) or not r.headers["Content-Type"].startswith("application/json"):
            bad.append((per, r.status_code))
    assert not bad, bad


@pytest.mark.parametrize("key,module", cases([sm for sm in SM if sm[1] == "flood"]))
def test_raster_for_flood_module_is_clean_json_error(key, module):
    s = d.served_state(key)
    slug = d.served_module_indicators(s["code"], "flood")[0]["slug"]
    r = be.get("/raster/metadata", module="flood", indicator=slug, geography_code=s["code"], period=s["latest_time_period"])
    assert 400 <= r.status_code < 500
    assert r.headers["Content-Type"].startswith("application/json") and r.json().get("error")


@pytest.mark.parametrize("bad", ["../etc/passwd", "2026-13", "", "9999_99", "%00"])
def test_raster_bad_period_is_client_error_json(bad):
    key = next((k for k, _ in RASTERS), None)
    if key is None:
        pytest.skip("no raster-enabled state served here")
    _, p = _layer(*next(r for r in RASTERS if r[0] == key))
    r = be.get("/raster/metadata", **{**p, "period": bad})
    assert 400 <= r.status_code < 500 and r.headers["Content-Type"].startswith("application/json")


# ---------------------------------------------------------------- hostile GraphQL input

HOSTILE = ["'; DROP TABLE x;--", "a" * 5000, "\\u0000", "<script>1</script>", "%s%s%n"]


@pytest.mark.parametrize("junk", HOSTILE, ids=["sqli", "long", "nul", "xss", "fmt"])
@pytest.mark.parametrize("op", ["districtViewData", "tableData", "districtMapData", "revCircleViewData", "revCircleMapData"])
def test_hostile_slug_is_empty_or_error_never_500(op, junk):
    s = d.served_states()[0]
    r = d.gql(q(op, junk.replace('"', "'"), "flood", s["latest_time_period"], s["code"]))
    assert "data" in r or "errors" in r
    msg = str(r.get("errors") or "")
    assert "Traceback" not in msg and "django" not in msg.lower()


@pytest.mark.parametrize("junk", HOSTILE[:3], ids=["sqli", "long", "nul"])
def test_hostile_state_code_and_module(junk):
    for query in (
        '{ indicators(stateCode:"%s"){ slug } }' % junk,
        '{ getDataTimePeriods(module:"%s",stateCode:"18"){ value } }' % junk,
        '{ indicatorsByCategory(stateCode:"%s",module:"flood"){ slug } }' % junk,
    ):
        r = be.gql(query)
        assert r.status_code < 500, (query[:60], r.status_code)


def test_oversized_code_list_does_not_crash():
    codes = ",".join('"%d"' % i for i in range(500))
    r = be.gql('{ districtViewData(indcFilter:{slug:"risk-score",module:"flood"}, dataFilter:{dataPeriod:"2026_10"}, geoFilter:{code:[%s]}) }' % codes)
    assert r.status_code < 500


def test_variables_wrong_type_is_validation_error():
    r = requests.post(be.GRAPHQL_URL, json={"query": "query($c:[ID]){ getDistrictRevCircle(geoFilter:{code:$c,type:\"district\"}) }", "variables": {"c": {"x": 1}}}, timeout=60)
    assert r.status_code < 500 and r.json().get("errors")


def test_unknown_field_is_validation_error_not_500():
    r = be.gql("{ getStates { nonexistentField } }")
    assert r.status_code < 500 and r.json()["errors"]


def test_mutations_are_not_exposed():
    r = be.gql("mutation { __typename }")
    assert r.status_code == 400 or r.json().get("errors")


# ---------------------------------------------------------------- headers

def test_graphql_cors_preflight_allows_browser_post():
    origin = Config.BASE_URL.rstrip("/") or "https://drr.civicdataspace.in"
    r = requests.options(
        be.GRAPHQL_URL,
        headers={"Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"},
        timeout=30,
    )
    assert r.status_code in (200, 204), r.status_code
    allow = r.headers.get("Access-Control-Allow-Origin", "")
    assert allow in ("*", origin), f"CORS origin header {allow!r}"


def test_graphql_response_is_json_and_not_html_error():
    r = be.gql("{ getStates { slug } }")
    assert r.headers["Content-Type"].startswith("application/json")


@pytest.mark.parametrize("path", ["/raster/metadata", "/raster/value", "/chart-types/ASSAM_DISTRICT"])
def test_rest_routes_do_not_leak_server_internals_on_bad_input(path):
    r = be.get(path, module="'", indicator="'", geography_code="'", period="'", lat="'", lng="'")
    assert r.status_code < 500
    assert "Traceback" not in r.text and "settings.py" not in r.text
