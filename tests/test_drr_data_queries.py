"""
IDS-DRR backend data layer: districtViewData, tableData, districtMapData,
revCircleViewData, revCircleMapData, getTimeTrends, getDistrictRevCircle.

Read-only GraphQL queries against the dev backend (IDS_DRR_BACKEND_GRAPHQL_URL),
always at the newest period to keep requests cheap (full-period tableData is slow).

Run:
    pytest tests/test_drr_data_queries.py -v
"""

import pytest

from utils.idsdrr_backend import gql, gql_data, latest_period

STATES = [
    pytest.param("assam", "18", "flood", id="assam-flood"),
    pytest.param("assam", "18", "heat", id="assam-heat"),
    pytest.param("bihar", "10", "flood", id="bihar-flood"),
    pytest.param("himachal-pradesh", "02", "flood", id="himachal-flood"),
    pytest.param("odisha", "21", "flood", id="odisha-flood"),
    pytest.param("odisha", "21", "heat", id="odisha-heat"),
    pytest.param("uttar-pradesh", "09", "flood", id="up-flood"),
]
SLUG = "sum-population"


def _filters(module, period, codes, slug=SLUG):
    code_list = ", ".join(f'"{c}"' for c in codes)
    return (
        f'indcFilter: {{slug: "{slug}", module: "{module}"}}, '
        f'dataFilter: {{dataPeriod: "{period}"}}, '
        f"geoFilter: {{code: [{code_list}]}}"
    )


def _number(cell):
    """'2468072.0 number' -> 2468072.0 (the frontend splits on whitespace the same way)."""
    return float(cell["value"].split()[0])


@pytest.fixture(scope="module")
def period():
    cache = {}

    def get(code, module):
        if (code, module) not in cache:
            cache[(code, module)] = latest_period(code, module)
        return cache[(code, module)]

    return get


@pytest.fixture(scope="module")
def assam_districts():
    rows = gql_data('{ getDistrictRevCircle(geoFilter: {code: ["18"], type: "district"}) }')[
        "getDistrictRevCircle"
    ]
    return [r["code"] for r in rows]


@pytest.mark.flow
class TestDistrictViewData:
    @pytest.mark.parametrize("slug,code,module", STATES)
    def test_state_lists_districts_sorted_by_value(self, slug, code, module, period):
        """A state code returns one row per district, highest value first"""
        rows = gql_data(
            f"{{ districtViewData({_filters(module, period(code, module), [code])}) }}"
        )["districtViewData"]

        assert rows, f"{slug}/{module}: no district rows"
        for row in rows:
            assert row["district-code"].startswith(f"{code}-")
            assert row["district"]
            assert row[SLUG]["title"]
        values = [_number(r[SLUG]) for r in rows]
        assert values == sorted(values, reverse=True), f"{slug}/{module}: not sorted desc"

    def test_multiple_codes_return_exactly_those_districts(self, period, assam_districts):
        """Several district codes are matched exactly (no children, no state expansion)"""
        pick = assam_districts[:2]
        rows = gql_data(
            f"{{ districtViewData({_filters('flood', period('18', 'flood'), pick)}) }}"
        )["districtViewData"]
        assert sorted(r["district-code"] for r in rows) == sorted(pick)

    def test_unknown_slug_is_empty(self, period):
        rows = gql_data(
            f"{{ districtViewData({_filters('flood', period('18', 'flood'), ['18'], 'qa-no-such')}) }}"
        )["districtViewData"]
        assert rows == []

    def test_unknown_code_is_empty(self, period):
        rows = gql_data(
            f"{{ districtViewData({_filters('flood', period('18', 'flood'), ['qa-none'])}) }}"
        )["districtViewData"]
        assert rows == []

    @pytest.mark.negative
    @pytest.mark.parametrize("bad", ["abc", "2026-10", "1999_01"])
    def test_bad_or_empty_period_returns_empty_not_error(self, bad):
        """A period with no data yields an empty list, never a server error"""
        response = gql(f"{{ districtViewData({_filters('flood', bad, ['18'])}) }}")
        assert response.status_code == 200, response.text[:200]
        body = response.json()
        assert not body.get("errors"), body["errors"]
        assert body["data"]["districtViewData"] == []

    @pytest.mark.negative
    def test_missing_required_arguments_is_graphql_error(self):
        response = gql("{ districtViewData }")
        assert response.status_code < 500
        assert response.json()["errors"]

    @pytest.mark.pending_pr("IDS-DRR-Data-Management#138")
    def test_omitted_module_matches_flood_not_whichever_module_wrote_last(self, period):
        """indcFilter with no module must behave like module: "flood" (the documented
        default), not silently return whatever module's row happens to win in the
        DB. sum-population is stored once per module per district, so without a
        module filter the two rows for the same district compete; only their value
        string format differs (heat's carries a trailing " number", flood's does
        not), which is what lets this test tell them apart without relying on
        query ordering being stable forever.
        """
        code = "21-388"
        p = period("21", "flood")
        omitted = gql_data(
            f'{{ districtViewData(indcFilter: {{slug: "{SLUG}"}}, '
            f'dataFilter: {{dataPeriod: "{p}"}}, geoFilter: {{code: ["{code}"]}}) }}'
        )["districtViewData"]
        flood = gql_data(
            f"{{ districtViewData({_filters('flood', p, [code])}) }}"
        )["districtViewData"]

        assert omitted and flood, "fixture district has no rows this period"
        assert omitted[0][SLUG]["value"] == flood[0][SLUG]["value"], (
            "module-omitted districtViewData diverged from explicit module=flood: "
            f"{omitted[0][SLUG]['value']!r} != {flood[0][SLUG]['value']!r}"
        )


@pytest.mark.flow
class TestTableData:
    @pytest.mark.parametrize("slug,code,module", STATES)
    def test_state_table_has_district_and_child_rows(self, slug, code, module, period):
        rows = gql_data(
            f"{{ tableData({_filters(module, period(code, module), [code])}) }}"
        )["tableData"]

        assert rows, f"{slug}/{module}: empty table"
        for row in rows:
            assert row["type"] and row["region-name"]
            assert SLUG in row and row[SLUG]["title"]

    def test_district_scope_lists_district_first(self, period, assam_districts):
        """Single district code: the district row comes before its revenue circles"""
        rows = gql_data(
            f"{{ tableData({_filters('flood', period('18', 'flood'), [assam_districts[0]])}) }}"
        )["tableData"]
        assert rows[0]["type"] == "DISTRICT"
        assert rows[0]["district-code"] == assam_districts[0]
        assert all(r["type"] == "REVENUE CIRCLE" for r in rows[1:])

    def test_indicator_filter_includes_children(self, period):
        """A parent slug returns its child indicators' columns too"""
        rows = gql_data(
            f"{{ tableData({_filters('flood', period('18', 'flood'), ['18'], 'risk-score')}) }}"
        )["tableData"]
        columns = {k for r in rows for k, v in r.items() if isinstance(v, dict)}
        assert "risk-score" in columns
        assert len(columns) > 1, f"parent slug returned only {columns}"

    def test_unknown_slug_has_no_indicator_columns(self, period):
        rows = gql_data(
            f"{{ tableData({_filters('flood', period('18', 'flood'), ['18'], 'qa-no-such')}) }}"
        )["tableData"]
        assert all(not any(isinstance(v, dict) for v in r.values()) for r in rows)

    def test_unknown_geo_code_is_empty(self, period):
        rows = gql_data(
            f"{{ tableData({_filters('flood', period('18', 'flood'), ['qa-none'])}) }}"
        )["tableData"]
        assert rows == []

    def test_period_without_data_is_empty(self):
        rows = gql_data(f"{{ tableData({_filters('flood', '1999_01', ['18'])}) }}")["tableData"]
        assert all(not any(isinstance(v, dict) for v in r.values()) for r in rows)


@pytest.mark.flow
class TestMapData:
    @pytest.mark.parametrize("slug,code,module", STATES)
    def test_district_map_is_feature_collection(self, slug, code, module, period):
        fc = gql_data(
            f"{{ districtMapData({_filters(module, period(code, module), [code])}) }}"
        )["districtMapData"]

        assert fc["type"] == "FeatureCollection"
        assert fc["features"], f"{slug}/{module}: no features"
        for f in fc["features"][:10]:
            assert f["type"] == "Feature"
            assert f["geometry"]["type"] in ("Polygon", "MultiPolygon")
            assert f["properties"]["code"].startswith(f"{code}-")
            assert f["properties"]["name"]
        assert any(
            SLUG in f["properties"] for f in fc["features"]
        ), f"{slug}/{module}: no feature carries the {SLUG} value"

    def test_district_map_unknown_code_has_no_features(self, period):
        fc = gql_data(
            f"{{ districtMapData({_filters('flood', period('18', 'flood'), ['qa-none'])}) }}"
        )["districtMapData"]
        assert fc["features"] == []

    @pytest.mark.parametrize("slug,code,module", STATES)
    def test_rev_circle_map_is_feature_collection(self, slug, code, module, period):
        fc = gql_data(
            f"{{ revCircleMapData({_filters(module, period(code, module), [code])}) }}"
        )["revCircleMapData"]

        assert fc["type"] == "FeatureCollection"
        assert fc["features"], f"{slug}/{module}: no child features"
        assert all(f["properties"]["name"] for f in fc["features"])

    def test_rev_circle_map_unknown_code_is_empty(self, period):
        fc = gql_data(
            f"{{ revCircleMapData({_filters('flood', period('18', 'flood'), ['qa-none'])}) }}"
        )["revCircleMapData"]
        assert fc["features"] == []


@pytest.mark.flow
class TestRevCircleViewData:
    @pytest.mark.parametrize("slug,code,module", STATES)
    def test_first_district_has_a_row_with_parent_state(self, slug, code, module, period):
        districts = gql_data(
            f'{{ getDistrictRevCircle(geoFilter: {{code: ["{code}"], type: "district"}}) }}'
        )["getDistrictRevCircle"]
        district = districts[0]["code"]
        rows = gql_data(
            f"{{ revCircleViewData({_filters(module, period(code, module), [district])}) }}"
        )["revCircleViewData"]

        assert rows, f"{slug}/{module}: no rows for {district}"
        row = rows[0]
        assert row["district-code"] == district
        assert row["state-code"] == code
        assert row[SLUG]["title"]

    def test_unknown_code_is_empty(self, period):
        rows = gql_data(
            f"{{ revCircleViewData({_filters('flood', period('18', 'flood'), ['qa-none'])}) }}"
        )["revCircleViewData"]
        assert rows == []

    @pytest.mark.negative
    def test_bad_period_is_empty_not_error(self):
        response = gql(f"{{ revCircleViewData({_filters('flood', 'abc', ['18-309'])}) }}")
        assert response.status_code == 200
        body = response.json()
        assert not body.get("errors"), body["errors"]
        assert body["data"]["revCircleViewData"] == []


@pytest.mark.flow
class TestTimeTrends:
    def _trend(self, period, data_period="2026_10", extra="", code="18-309"):
        q = (
            f'{{ getTimeTrends(indcFilter: {{slug: "{SLUG}"}}, '
            f'dataFilter: {{dataPeriod: "{data_period}"{extra}}}, '
            f'geoFilter: {{code: ["{code}"]}}) }}'
        )
        return gql(q)

    def test_3m_returns_four_consecutive_months_ending_at_period(self):
        trend = self._trend(None, extra=', period: "3M"').json()["data"]["getTimeTrends"][SLUG]
        assert sorted(trend) == ["2026_07", "2026_08", "2026_09", "2026_10"]

    def test_1y_returns_thirteen_months_ending_at_period(self):
        trend = self._trend(None, extra=', period: "1Y"').json()["data"]["getTimeTrends"][SLUG]
        assert len(trend) == 13
        assert min(trend) == "2025_10" and max(trend) == "2026_10"

    def test_series_rows_carry_geography_and_value(self):
        trend = self._trend(None, extra=', period: "3M"').json()["data"]["getTimeTrends"][SLUG]
        rows = trend["2026_10"]
        assert rows and all(SLUG in r for r in rows)
        assert any(r.get("district-code") == "18-309" for r in rows)

    def test_year_rollover_crosses_january(self):
        trend = self._trend(None, data_period="2026_01", extra=', period: "3M"').json()["data"][
            "getTimeTrends"
        ][SLUG]
        assert sorted(trend) == ["2025_10", "2025_11", "2025_12", "2026_01"]

    @pytest.mark.negative
    @pytest.mark.parametrize("bad", ["abc", "2026-10", "2026", ""])
    def test_malformed_period_is_not_a_server_error(self, bad):
        response = self._trend(None, data_period=bad, extra=', period: "3M"')
        assert response.status_code < 500, f"{bad!r}: HTTP {response.status_code}"
        body = response.json()
        assert body.get("errors"), f"{bad!r}: silently accepted: {str(body)[:150]}"

    @pytest.mark.negative
    @pytest.mark.xfail(
        strict=True,
        reason="DRR-API: getTimeTrends leaks raw Python ValueError text for a malformed data_period",
    )
    def test_malformed_period_error_is_not_a_python_exception_message(self):
        body = self._trend(None, data_period="abc", extra=', period: "3M"').json()
        message = body["errors"][0]["message"]
        assert "invalid literal" not in message and "base 10" not in message, message


@pytest.mark.flow
class TestDistrictRevCircle:
    def _call(self, code, type_):
        return gql_data(
            f'{{ getDistrictRevCircle(geoFilter: {{code: ["{code}"], type: "{type_}"}}) }}'
        )["getDistrictRevCircle"]

    @pytest.mark.parametrize("variant", ["district", "DISTRICT", " District "])
    def test_district_type_is_case_and_space_insensitive(self, variant):
        rows = self._call("18", variant)
        assert isinstance(rows, list) and rows
        assert all(r["code"].startswith("18-") and r["district"] for r in rows)

    @pytest.mark.parametrize("variant", ["revenue-circle", "REVENUE CIRCLE", "Revenue-Circle"])
    def test_revenue_circle_type_normalises_and_groups_by_district(self, variant):
        grouped = self._call("18", variant)
        assert isinstance(grouped, dict) and grouped
        name, circles = next(iter(grouped.items()))
        assert circles and all(
            c["district_code"].startswith("18-") and c["code"].startswith(c["district_code"])
            for c in circles
        ), name

    def test_unknown_type_is_empty_object(self):
        assert self._call("18", "qa-unknown") == {}

    def test_unknown_state_code_is_empty(self):
        assert self._call("qa-none", "district") == []
