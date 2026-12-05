"""
IDS-DRR backend metadata queries: getStates, getDataTimePeriods, indicators,
indicatorsByCategory. Read-only GraphQL against the dev backend.

Run:
    pytest tests/test_drr_metadata_queries.py -v
"""

import re

import pytest

from utils.idsdrr_backend import gql_data

PERIOD = re.compile(r"^\d{4}_(0[1-9]|1[0-2])$")
STATE_FIELDS = (
    "name slug code center bounds child_type resource_id modules time_periods latest_time_period"
)


def _walk(node, depth=1):
    yield node, depth
    for child in node["children"]:
        yield from _walk(child, depth + 1)


@pytest.fixture(scope="module")
def states():
    return gql_data(f"{{ getStates {{ {STATE_FIELDS} }} }}")["getStates"]


@pytest.mark.flow
class TestGetStates:
    def test_full_frontend_selection_shape(self, states):
        assert states
        for s in states:
            assert s["name"] and s["slug"] and s["code"] and s["child_type"]
            assert re.fullmatch(r"[a-z0-9-]+", s["slug"]), s["slug"]
            assert s["modules"], f"{s['slug']}: no modules"

    def test_center_is_lat_lng_inside_bounds(self, states):
        for s in states:
            lat, lng = s["center"]
            (south, west), (north, east) = s["bounds"]
            assert south < north and west < east, s["slug"]
            assert south <= lat <= north and west <= lng <= east, s["slug"]
            assert 6 < lat < 38 and 68 < lng < 98, f"{s['slug']}: not in India (lat,lng order?)"

    def test_time_periods_are_valid_newest_first_and_latest_is_first(self, states):
        for s in states:
            periods = s["time_periods"]
            assert periods, s["slug"]
            assert all(PERIOD.match(p) for p in periods), s["slug"]
            assert periods == sorted(periods, reverse=True), s["slug"]
            assert s["latest_time_period"] == periods[0], s["slug"]

    def test_codes_and_slugs_are_unique(self, states):
        assert len({s["code"] for s in states}) == len(states)
        assert len({s["slug"] for s in states}) == len(states)

    def test_module_argument_scopes_periods_to_module(self, states):
        heat = {
            s["slug"]: s
            for s in gql_data(f'{{ getStates(module: "heat") {{ {STATE_FIELDS} }} }}')["getStates"]
        }
        flood = {s["slug"]: s for s in states}
        assert heat.keys() == flood.keys()
        for slug, s in heat.items():
            if "heat" in s["modules"]:
                assert s["latest_time_period"], f"{slug}: heat state with no heat data"
            else:
                assert s["time_periods"] == [], f"{slug}: no heat module but has heat periods"

    def test_default_module_is_flood(self, states):
        explicit = gql_data(f'{{ getStates(module: "flood") {{ slug time_periods }} }}')["getStates"]
        assert [(s["slug"], s["time_periods"]) for s in explicit] == [
            (s["slug"], s["time_periods"]) for s in states
        ]


@pytest.mark.flow
class TestGetDataTimePeriods:
    def _periods(self, args=""):
        rows = gql_data(f"{{ getDataTimePeriods{args} {{ value }} }}")["getDataTimePeriods"]
        return [r["value"] for r in rows]

    def test_default_is_valid_and_newest_first(self):
        periods = self._periods()
        assert periods and all(PERIOD.match(p) for p in periods)
        assert periods == sorted(periods, reverse=True)
        assert len(periods) == len(set(periods))

    def test_agrees_with_get_states_per_state_and_module(self, states):
        for s in states:
            for module in s["modules"]:
                via_states = gql_data(
                    f'{{ getStates(module: "{module}") {{ code time_periods }} }}'
                )["getStates"]
                expected = next(x for x in via_states if x["code"] == s["code"])["time_periods"]
                assert self._periods(f'(module: "{module}", stateCode: "{s["code"]}")') == expected, (
                    f"{s['slug']}/{module}"
                )

    def test_module_without_data_is_empty(self):
        assert self._periods('(module: "qa-no-such-module")') == []

    def test_unknown_state_is_empty(self):
        assert self._periods('(stateCode: "qa-none")') == []

    def test_state_scope_is_subset_of_global(self):
        assert set(self._periods('(stateCode: "18")')) <= set(self._periods())


@pytest.mark.flow
class TestIndicatorsByCategory:
    def _tree(self, args):
        return gql_data(
            f"{{ indicatorsByCategory{args} {{ slug name description IDS_dataSpace "
            "is_raster_available raster_polarity children { slug name is_raster_available "
            "raster_polarity children { slug name is_raster_available raster_polarity "
            "children { slug name is_raster_available raster_polarity } } } } }"
        )["indicatorsByCategory"]

    @pytest.mark.parametrize(
        "code,module", [("18", "flood"), ("18", "heat"), ("21", "heat"), ("10", "flood")]
    )
    def test_state_tree_is_root_pillar_indicator(self, code, module):
        roots = self._tree(f'(stateCode: "{code}", module: "{module}")')
        assert len(roots) == 1, f"{code}/{module}: expected one root, got {len(roots)}"
        nodes = list(_walk(roots[0]))
        depths = {d for _, d in nodes}
        assert depths == {1, 2, 3}, f"{code}/{module}: levels {depths}"
        assert all(n["name"] and n["slug"] for n, _ in nodes)
        slugs = [n["slug"] for n, d in nodes if d > 1]
        assert all(n["children"] == [] for n, d in nodes if d == 3)
        assert len(slugs) == len(set(slugs)), "duplicate slug inside one tree"

    def test_module_changes_the_tree(self):
        flood = self._tree('(stateCode: "18", module: "flood")')[0]["slug"]
        heat = self._tree('(stateCode: "18", module: "heat")')[0]["slug"]
        assert (flood, heat) == ("risk-score", "heat-risk-score")

    def test_module_with_no_indicators_in_state_is_empty(self):
        assert self._tree('(stateCode: "10", module: "heat")') == []

    def test_only_heat_raster_indicators_flag_raster(self):
        for module, expect in (("flood", set()), ("heat", {"land-surface-temperature"})):
            tree = self._tree(f'(stateCode: "18", module: "{module}")')
            flagged = {n["slug"] for r in tree for n, _ in _walk(r) if n["is_raster_available"]}
            assert flagged == expect, f"{module}: {flagged}"

    def test_unknown_parent_and_state_are_empty(self):
        assert self._tree("(parentId: 999999999)") == []
        assert self._tree('(stateCode: "qa-none")') == []

    def test_every_node_has_boolean_flags(self):
        roots = self._tree('(stateCode: "18")')
        for n, _ in _walk(roots[0]):
            assert isinstance(n["is_raster_available"], bool)
            assert isinstance(n["raster_polarity"], bool)


@pytest.mark.flow
class TestIndicators:
    FIELDS = "slug name short_description long_description unit__name IDS_dataSpace module"

    def _list(self, args=""):
        return gql_data(f"{{ indicators{args} {{ {self.FIELDS} }} }}")["indicators"]

    def test_row_shape_uses_aliased_fields(self):
        rows = self._list('(stateCode: "18")')
        assert rows
        for r in rows:
            assert r["slug"] and r["name"] and r["module"]
            assert set(r) == set(self.FIELDS.split())

    def test_slug_filter_returns_indicator_and_its_children(self):
        rows = self._list('(stateCode: "18", indcFilter: {slug: "risk-score", module: "flood"})')
        slugs = {r["slug"] for r in rows}
        assert "risk-score" in slugs and "flood-hazard" in slugs
        assert {r["module"] for r in rows} == {"flood"}

    def test_state_scope_is_subset_of_all(self):
        everything = {(r["slug"], r["module"]) for r in self._list()}
        scoped = {(r["slug"], r["module"]) for r in self._list('(stateCode: "18")')}
        assert scoped and scoped <= everything

    def test_unknown_slug_and_state_are_empty(self):
        assert self._list('(indcFilter: {slug: "qa-no-such"})') == []
        assert self._list('(stateCode: "qa-none")') == []

    @pytest.mark.parametrize("code,module", [("18", "flood"), ("18", "heat"), ("21", "heat")])
    def test_agrees_with_category_tree(self, code, module):
        """Visible indicators listed == nodes of the category tree for the same scope"""
        listed = {r["slug"] for r in self._list(f'(stateCode: "{code}")') if r["module"] == module}
        roots = gql_data(
            f'{{ indicatorsByCategory(stateCode: "{code}", module: "{module}") '
            "{ slug children { slug children { slug children { slug } } } } }"
        )["indicatorsByCategory"]
        tree = {n["slug"] for r in roots for n, _ in _walk(r)}
        assert listed == tree

    @pytest.mark.xfail(
        strict=True,
        reason="DRR-API: indicators(indcFilter: {module}) without a slug returns [] instead of that module's indicators",
    )
    def test_module_only_filter_returns_module_indicators(self):
        rows = self._list('(indcFilter: {module: "heat"})')
        assert rows and {r["module"] for r in rows} == {"heat"}
