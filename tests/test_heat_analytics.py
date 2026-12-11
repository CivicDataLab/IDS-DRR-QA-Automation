"""
Heat module analytics (/<state>/heat/analytics) for every state that serves heat.

States and indicator names come from config/states/*.yaml (`modules.heat`),
which the sidebar test keeps in step with what is actually served. Heat has no
Chart view (module branding turns it off), so chart is asserted as absent.

Run:
    pytest tests/test_heat_analytics.py -v
"""

import pytest
from selenium.webdriver.common.by import By

from locators.module_analytics_locators import AnalyticsViewLocators, DetailPaneLocators
from pages.module_analytics_page import ModuleAnalyticsPage
from utils.state_config_loader import get_config_loader

LOADER = get_config_loader()
HEAT_STATES = LOADER.get_states_with_module("heat")
ROOT = "heat-risk-score"
RISK_LABELS = {"Very Low Risk", "Low Risk", "Medium Risk", "High Risk", "Very High Risk"}
SECTION_NAMES = {
    "hazard": "Hazard",
    "exposure": "Exposure",
    "vulnerability": "Vulnerability",
    "government_response": "Government Response",
}


def _slug(state_key):
    return state_key.replace("_", "-")


def _heat_params():
    return [
        (state_key, section)
        for state_key in HEAT_STATES
        for section, data in LOADER.get_module_sections(state_key, "heat").items()
        if data.get("indicators")
    ]


def _names(state_key, section):
    return [i["name"] for i in LOADER.get_module_sections(state_key, "heat")[section]["indicators"]]


@pytest.fixture
def page(driver):
    return ModuleAnalyticsPage(driver)


@pytest.mark.multistate
@pytest.mark.parametrize("state_key", HEAT_STATES)
class TestHeatDashboard:
    def test_sidebar_matches_config(self, driver, page, state_key):
        """Served heat indicators equal the heat sections recorded in the state YAML"""
        page.open(_slug(state_key), "heat", ROOT)
        served = page.sidebar_indicators()
        expected = {
            SECTION_NAMES[s]: _names(state_key, s)
            for s, d in LOADER.get_module_sections(state_key, "heat").items()
        }
        actual = {k: v for k, v in served.items() if k != "root"}
        assert served["root"] == "Composite Heat Risk"
        assert actual == expected, f"{state_key} heat sidebar drifted from config: {actual} != {expected}"

    def test_only_map_and_table_views_offered(self, driver, page, state_key):
        """Heat offers Map and Table views only; Chart is switched off for the module"""
        page.open(_slug(state_key), "heat", ROOT)
        assert page.offered_views() == ["Map View", "Table View"]

    def test_chart_deep_link_falls_back_to_a_supported_view(self, driver, page, state_key):
        """?view=chart on heat lands on a rendered supported view, not an error"""
        page.open_query(_slug(state_key), "heat", f"indicator={ROOT}&view=chart")
        assert page.wait_for_map() > 0
        assert "Error" not in page.main_text()

    def test_map_renders_districts_and_legend(self, driver, page, state_key):
        """Heat map draws district polygons with the five-step risk legend"""
        page.open(_slug(state_key), "heat", ROOT, view="map")
        assert page.wait_for_map() >= 10, "heat map drew too few district polygons"
        text = page.main_text()
        missing = [label for label in RISK_LABELS if label not in text]
        assert not missing, f"legend missing {missing}"
        assert "Error loading map data" not in text

    def test_table_renders_composite_and_section_columns(self, driver, page, state_key):
        """Heat table lists regions with the composite score and the four section scores"""
        page.open(_slug(state_key), "heat", ROOT, view="table")
        page.wait_for_table()
        headers = page.table_headers()
        assert headers[:3] == ["Region Name", "Region Boundary", "Composite Heat Risk"]
        # section column order differs between prod and preview, so compare as a set
        assert sorted(headers[3:]) == ["Exposure", "Government Response", "Hazard", "Vulnerability"], headers
        assert page.table_rows(), "heat table has no rows"
        scores = {v for col in range(2, 7) for v in page.table_column(col)}
        assert scores <= RISK_LABELS | {"NA", ""}, f"unexpected score cells: {scores - RISK_LABELS}"

    def test_default_time_period_is_added_to_url(self, driver, page, state_key):
        """A heat deep link without time-period is given the latest available month"""
        page.open(_slug(state_key), "heat", ROOT)
        assert page.wait_for_query("time-period")

    def test_report_download_is_disabled_with_coming_soon(self, driver, page, state_key):
        """Download Report is marked 'Coming soon' and cannot be triggered for heat"""
        page.open(_slug(state_key), "heat", ROOT)
        button = page.download_report_button()
        assert "Coming soon" in button.text
        assert button.get_attribute("disabled") is not None or button.get_attribute("aria-disabled") == "true"

    def test_about_pane_does_not_talk_about_flood(self, driver, page, state_key):
        """The 'Know your risk indicators' pane on a heat dashboard must not mention flood risk"""
        page.open(_slug(state_key), "heat", ROOT)
        calc = driver.find_element(*DetailPaneLocators.ABOUT_CALCULATION).text
        assert "Flood" not in calc, f"heat dashboard shows flood copy: {calc!r}"


@pytest.mark.multistate
@pytest.mark.section_coverage
@pytest.mark.parametrize("state_key,section", _heat_params())
class TestHeatIndicators:
    def test_every_indicator_renders_on_map(self, driver, page, state_key, section):
        """Each heat indicator in the section selects, retitles the heading and draws the map"""
        page.open(_slug(state_key), "heat", ROOT, view="map")
        for name in _names(state_key, section):
            page.select_indicator(name)
            page.wait_for_heading(name)
            assert page.wait_for_map() >= 10, f"{state_key}/{name}: map drew too few polygons"
            assert "Error loading map data" not in page.main_text(), f"{state_key}/{name}: map error"

    def test_every_indicator_renders_in_table(self, driver, page, state_key, section):
        """Each heat indicator shows a populated table with its own column"""
        page.open(_slug(state_key), "heat", ROOT, view="table")
        for name in _names(state_key, section):
            page.select_indicator(name)
            headers = page.wait_for_table_column(name)
            assert page.table_rows(), f"{state_key}/{name}: table empty"
            assert name in headers, f"{state_key}/{name}: no column titled for the indicator: {headers}"
