"""
Source-vs-served helpers for the IDS-DRR data tests (tests/test_drr_data.py).

Source = CivicDataLab/ids-drr-india-plugin on GitHub (config.toml, indicator and data CSVs,
geojson, heat rasters), fetched at test time and cached for the session, so the tests follow
the data. Served = the IDS-DRR backend GraphQL API. Read-only: GET and GraphQL queries only.
"""

import csv
import io
import json
import os
import re
import time
import tomllib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache

import pytest
import requests

from config.config import Config

REPO = "CivicDataLab/ids-drr-india-plugin"
BRANCH = os.getenv("DRR_SOURCE_BRANCH", "main")
RAW = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}"
TREE = f"https://api.github.com/repos/{REPO}/git/trees/{BRANCH}?recursive=1"
HEADERS = {"User-Agent": "IDS-DRR-QA-Automation/read-only-probe"}
GQL_HEADERS = {**HEADERS, "Content-Type": "application/json"}

MODULES = {
    "assam": ["flood", "heat"],
    "bihar": ["flood"],
    "himachal_pradesh": ["flood"],
    "odisha": ["flood", "heat"],
    "uttar_pradesh": ["flood"],
}
GEO_PREFIX = {"assam": "assam", "bihar": "bihar", "himachal_pradesh": "hp", "odisha": "odisha", "uttar_pradesh": "up"}


def gql(query):
    """POST a GraphQL query; fail the test on transport errors, return the decoded body."""
    for attempt in range(3):
        try:
            return requests.post(
                Config.IDS_DRR_BACKEND_GRAPHQL_URL, json={"query": query}, headers=GQL_HEADERS, timeout=90
            ).json()
        except (requests.RequestException, ValueError) as exc:
            if attempt == 2:
                pytest.fail(f"IDS-DRR backend unreachable: {type(exc).__name__}: {exc}")
            time.sleep(2)


def _github(url, headers=None):
    """GET from GitHub; skip (not fail) the test when GitHub is unreachable or rejects us."""
    h = {**HEADERS, **(headers or {})}
    if os.getenv("GITHUB_TOKEN") and "api.github.com" in url:
        h["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    try:
        r = requests.get(url, headers=h, timeout=120)
        r.raise_for_status()
        return r
    except requests.RequestException as exc:
        pytest.skip(f"source data on GitHub unreachable ({url}): {type(exc).__name__}: {exc}")


@cache
def source_text(path):
    return _github(f"{RAW}/{path}").text


@cache
def source_config():
    return tomllib.loads(source_text("config.toml"))


@cache
def source_tree():
    return [t["path"] for t in _github(TREE).json()["tree"]]


def state_config(key):
    return next(s for s in source_config()["states"] if s["name"].lower().replace(" ", "_") == key)


def module_config(key, module):
    return next(m for m in state_config(key)["modules"] if m["module"] == module)


@cache
def source_indicators(key, module):
    """Indicator rows from the CSV (slug lowercased, blank slugs dropped), in file order."""
    rows = csv.DictReader(io.StringIO(source_text(module_config(key, module)["indicators"])))
    out = []
    for r in rows:
        slug = (r["indicatorSlug"] or "").strip().lower()
        if slug:
            r["slug"] = slug
            r["visible"] = (r["visible_on_platform"] or "").strip() == "y"
            out.append(r)
    return out


def source_visible(key, module):
    return [r for r in source_indicators(key, module) if r["visible"]]


@cache
def source_data(key, module):
    """{periods, latest, rows (object-id -> row at the latest period), columns}."""
    reader = csv.DictReader(io.StringIO(source_text(module_config(key, module)["data"])))
    periods, by_period = set(), defaultdict(dict)
    for r in reader:
        periods.add(r["timeperiod"])
        by_period[r["timeperiod"]][r["object-id"]] = r
    latest = max(periods)
    return {"periods": periods, "latest": latest, "rows": by_period[latest], "columns": set(reader.fieldnames)}


def num(v):
    """Float from a source/served cell, None for blank/None/NaN."""
    if v is None:
        return None
    t = str(v).strip().split(" ")[0] if str(v).strip() else ""
    if t in ("", "None", "nan", "NaN"):
        return None
    try:
        return float(t)
    except ValueError:
        return None


@cache
def source_geo(key):
    """(district, child) = ([codes], [codes]) in feature order, plus child geo_type, from config + geojson."""
    pre = GEO_PREFIX[key]
    entries = [g for g in source_config()["geojson"] if g["path"].split("/")[-1].lower().startswith(pre)]
    dist = next(g for g in entries if g["geo_type"] == "DISTRICT")
    child = next(g for g in entries if g["geo_type"] != "DISTRICT")

    def codes(g):
        assert g["code_template"] == "{object_id}", g
        n = g.get("code_prefix_parts")
        feats = json.loads(source_text(g["path"]))["features"]
        return [
            "-".join(f["properties"]["object_id"].split("-")[:n]) if n else f["properties"]["object_id"]
            for f in feats
        ]

    return codes(dist), codes(child), child["geo_type"]


@cache
def source_rasters(key):
    """Periods that have a heat raster tif in the plugin repo."""
    folder = module_config(key, "heat")["raster_folder"] + "/"
    return {m.group(1) for p in source_tree() if p.startswith(folder) and (m := re.search(r"(\d{4}_\d{2})\.tif$", p))}


@cache
def served_states():
    return gql("{ getStates { name slug code modules resource_id time_periods latest_time_period child_type } }")["data"]["getStates"]


def served_state(key):
    """The served state, or skip: a hidden state (prod VISIBLE_STATES) has nothing to compare."""
    found = next((s for s in served_states() if s["slug"] == key.replace("_", "-")), None)
    if found is None:
        pytest.skip(f"{key} is not served on this environment")
    return found


@cache
def served_indicators(code):
    q = "name slug module unit__name IDS_dataSpace is_raster_available data_source long_description short_description"
    return gql('{ indicators(stateCode:"%s"){ %s } }' % (code, q))["data"]["indicators"]


def served_module_indicators(code, module):
    return [i for i in served_indicators(code) if i["module"] == module]


@cache
def served_tree(code, module):
    q = '{ indicatorsByCategory(stateCode:"%s",module:"%s"){ slug name children{ slug name children{ slug name children{ slug } } } } }'
    return gql(q % (code, module))["data"]["indicatorsByCategory"]


@cache
def served_periods(code, module):
    r = gql('{ getDataTimePeriods(module:"%s",stateCode:"%s"){ value } }' % (module, code))
    return [x["value"] for x in r["data"]["getDataTimePeriods"]]


@cache
def served_geo(code, geo_type):
    return gql('{ getDistrictRevCircle(geoFilter:{code:["%s"],type:"%s"}) }' % (code, geo_type))["data"]["getDistrictRevCircle"]


def served_child_codes(code, child_type):
    """[(child code, district code)] from getDistrictRevCircle for the state's child type."""
    return [(c["code"], c["district_code"]) for kids in served_geo(code, child_type).values() for c in kids]


def dvd_query(code, slug, period, module=None):
    mod = ',module:"%s"' % module if module else ""
    return gql(
        '{ districtViewData(indcFilter:{slug:"%s"%s}, dataFilter:{dataPeriod:"%s"}, geoFilter:{code:["%s"]}) }'
        % (slug, mod, period, code)
    )


@cache
def served_values(code, module, slug, period):
    """{district code: float|None} for one indicator, module-scoped."""
    rows = (dvd_query(code, slug, period, module).get("data") or {}).get("districtViewData") or []
    return {r["district-code"]: num((r.get(slug) or {}).get("value")) for r in rows}


@cache
def served_latest_values(code, module):
    """{slug: {district code: float|None}} at the served latest period for every served indicator."""
    latest = served_periods(code, module)[0]
    slugs = [i["slug"] for i in served_module_indicators(code, module)]
    with ThreadPoolExecutor(4) as ex:
        vals = list(ex.map(lambda s: served_values(code, module, s, latest), slugs))
    return dict(zip(slugs, vals))


@cache
def source_slug_by_period(key, module, slug):
    """{period: {object-id: float|None}} for one indicator at every geography level."""
    out = defaultdict(dict)
    for r in csv.DictReader(io.StringIO(source_text(module_config(key, module)["data"]))):
        out[r["timeperiod"]][r["object-id"]] = num(r.get(slug))
    return out


def served_geo_values(code, module, slug, period, child_type=None):
    """{district-code or child code: float|None} from districtViewData rows; code may be a district with child_type."""
    ty = ',type:"%s"' % child_type if child_type else ""
    q = '{ districtViewData(indcFilter:{slug:"%s",module:"%s"}, dataFilter:{dataPeriod:"%s"}, geoFilter:{code:["%s"]%s}) }'
    rows = (gql(q % (slug, module, period, code, ty)).get("data") or {}).get("districtViewData") or []
    return {(r.get("tehsil-code") or r.get("revenue-circle-code") or r["district-code"]): num((r.get(slug) or {}).get("value")) for r in rows}
