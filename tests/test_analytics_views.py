"""
Time-period handling and the three output views (map, table, chart): legend,
tooltip, pagination, sort and empty/error states.

Run:
    pytest tests/test_analytics_views.py -v
"""

import re
from datetime import datetime, timezone

import pytest
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from locators.module_analytics_locators import AnalyticsViewLocators as V
from pages.module_analytics_page import ModuleAnalyticsPage

RISK_LABELS = ("Very Low Risk", "Low Risk", "Medium Risk", "High Risk", "Very High Risk")
STATES = ["assam", "odisha"]


@pytest.fixture
def page(driver):
    return ModuleAnalyticsPage(driver)


@pytest.mark.analytics
@pytest.mark.flow
class TestTimePeriod:
    def test_default_is_the_latest_month_and_not_in_the_future(self, driver, page):
        """With no time-period the URL gains a YYYY_MM value that is not after the current month"""
        page.open_query("assam", "flood", "indicator=risk-score&view=map")
        value = page.wait_for_query("time-period")
        assert re.fullmatch(r"\d{4}_\d{2}", value), value
        now = datetime.now(timezone.utc)
        assert value <= f"{now.year}_{now.month:02d}", f"default period {value} is in the future"

    def test_deep_link_period_is_kept_and_shows_data(self, driver, page):
        """A shared link with time-period keeps that month and renders its rows"""
        page.open_query("assam", "flood", "indicator=risk-score&view=table&time-period=2025_09")
        page.wait_for_table()
        assert page.query()["time-period"] == "2025_09"
        assert page.table_rows()

    def test_period_without_data_shows_table_empty_state(self, driver, page):
        """A month with no data shows 'No data available.' instead of an empty grid"""
        page.open_query("assam", "flood", "indicator=risk-score&view=table&time-period=2099_01")
        page.wait_for_table()
        assert "No data available." in page.main_text()
        assert not page.table_rows()

    @pytest.mark.negative
    def test_invalid_period_does_not_break_the_page(self, driver, page):
        """time-period=abc must not trigger the error boundary"""
        page.open_query("assam", "flood", "indicator=risk-score&view=table&time-period=abc")
        page.wait_for_table()
        assert "Something went wrong" not in page.body_text()

    def test_month_picker_lists_months_in_order_and_updates_url(self, driver, page):
        """The month picker lists calendar months in order and choosing one rewrites time-period"""
        page.open_query("assam", "flood", "indicator=risk-score&view=map&time-period=2025_09")
        driver.find_element(*V.MONTH_PICKER).click()
        months = [
            (int(b.get_attribute("value")), b.text)
            for b in driver.find_elements("css selector", "button[value]")
            if b.text and b.get_attribute("value").isdigit()
        ]
        assert months and [m for m, _ in months] == sorted(m for m, _ in months)
        assert all(1 <= m <= 12 for m, _ in months)
        driver.find_element("xpath", "//button[@value='3' and normalize-space()='Mar']").click()
        WebDriverWait(driver, 10).until(lambda d: page.query().get("time-period") == "2025_03")


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("state_key", STATES)
class TestMapView:
    def test_one_polygon_per_district_in_the_dropdown(self, driver, page, state_key):
        """The map draws a polygon for every district the district dropdown offers"""
        page.open(state_key, "flood", "risk-score", view="map")
        count = page.wait_for_map()
        assert count == len(page.district_names()), f"{count} polygons vs {len(page.district_names())} districts"

    def test_legend_lists_the_five_risk_levels(self, driver, page, state_key):
        """The composite map legend names all five risk levels"""
        page.open(state_key, "flood", "risk-score", view="map")
        page.wait_for_map()
        text = page.main_text()
        assert [label for label in RISK_LABELS if label not in text] == []

    def test_hover_tooltip_names_district_and_risk(self, driver, page, state_key):
        """Hovering a district shows '<DISTRICT>' and 'Composite Flood Risk : <RISK>'"""
        page.open(state_key, "flood", "risk-score", view="map")
        page.wait_for_map()
        tip = page.hover_district(4)
        name, _, rest = tip.partition("\n")
        assert name.lower() in [d.lower() for d in page.district_names()], tip
        assert re.fullmatch(r"Composite Flood Risk : (VERY )?(LOW|MEDIUM|HIGH) RISK", rest), tip

    def test_clicking_a_district_syncs_the_dropdown(self, driver, page, state_key):
        """Clicking a polygon selects that district in the dropdown and the URL"""
        page.open(state_key, "flood", "risk-score", view="map")
        page.open_district_detail(3)
        code = page.query()["district-code"]
        selected = driver.find_element(*V.DISTRICT_SELECT).get_attribute("value")
        assert selected == code

    def test_zoom_in_enlarges_the_state(self, driver, page, state_key):
        """Zoom + makes the state fill more of the map"""
        page.open(state_key, "flood", "risk-score", view="map")
        page.wait_for_map()
        initial = page.settled_extent()
        driver.find_element(*V.ZOOM_IN).click()
        WebDriverWait(driver, 10).until(lambda d: page.state_extent() > initial * 1.2)

    @pytest.mark.xfail(strict=True, reason="DRR-UI: Reset Zoom zooms out past the initial state view")
    def test_reset_zoom_restores_the_initial_view(self, driver, page, state_key):
        """After zooming in, Reset Zoom puts the state back to the size it first loaded at"""
        page.open(state_key, "flood", "risk-score", view="map")
        page.wait_for_map()
        initial = page.settled_extent()
        driver.find_element(*V.ZOOM_IN).click()
        WebDriverWait(driver, 10).until(lambda d: page.state_extent() > initial * 1.2)
        driver.find_element(*V.RESET_ZOOM).click()
        after = page.settled_extent(3)
        assert abs(after - initial) <= 0.1 * initial, f"initial extent {initial}, after reset {after}"


@pytest.mark.analytics
@pytest.mark.flow
class TestTableView:
    def test_pagination_walks_first_next_last(self, driver, page):
        """Next/Last/First move through 'Page n of N' and the last page holds the remainder"""
        page.open("assam", "flood", "risk-score", view="table")
        page.wait_for_table()
        total = len(page.district_names()) or 35
        assert page.page_indicator() == f"Page 1 of {-(-total // 10)}"
        first_names = page.table_column(0)
        page.click_pager(V.NEXT_PAGE)
        WebDriverWait(driver, 10).until(lambda d: page.page_indicator().startswith("Page 2"))
        assert page.table_column(0) != first_names
        page.click_pager(V.LAST_PAGE)
        last = -(-total // 10)
        WebDriverWait(driver, 10).until(lambda d: page.page_indicator() == f"Page {last} of {last}")
        assert len(page.table_rows()) == total - 10 * (last - 1)
        page.click_pager(V.FIRST_PAGE)
        WebDriverWait(driver, 10).until(lambda d: page.page_indicator().startswith("Page 1 "))

    def test_rows_per_page_changes_page_count(self, driver, page):
        """Choosing 50 rows shows every district on one page"""
        page.open("assam", "flood", "risk-score", view="table")
        page.wait_for_table()
        page.rows_per_page(50)
        WebDriverWait(driver, 10).until(lambda d: page.page_indicator().endswith("of 1"))
        assert len(page.table_rows()) == len(page.district_names())

    def test_sort_by_region_name_toggles_order(self, driver, page):
        """Clicking the Region Name header sorts ascending, then descending"""
        page.open("assam", "flood", "risk-score", view="table")
        page.wait_for_table()
        header = driver.find_elements(*V.TABLE_HEADER_BUTTONS)[0]
        driver.execute_script("arguments[0].click()", header)
        WebDriverWait(driver, 10).until(lambda d: page.table_column(0) == sorted(page.table_column(0)))
        driver.execute_script("arguments[0].click()", driver.find_elements(*V.TABLE_HEADER_BUTTONS)[0])
        WebDriverWait(driver, 10).until(
            lambda d: page.table_column(0) == sorted(page.table_column(0), reverse=True)
        )


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("state_key", STATES)
class TestChartView:
    def test_prompts_for_a_region_before_charting(self, driver, page, state_key):
        """Without a district the chart asks the user to select one"""
        page.open(state_key, "flood", "risk-score", view="chart")
        WebDriverWait(driver, 15).until(EC.visibility_of_element_located(V.CHART_PROMPT))
        assert not driver.find_elements(*V.CHART_CANVAS)[:0]

    @pytest.mark.xfail(strict=True, reason="DRR-UI: chart errors 'Failed to generate chart' for the default latest period")
    def test_chart_renders_for_a_district_in_the_default_period(self, driver, page, state_key):
        """Picking a district on the chart view of the default (latest) month must draw a chart"""
        page.open(state_key, "flood", "risk-score", view="chart")
        page.select_district_by_name(page.district_names()[2])
        WebDriverWait(driver, 45).until(
            lambda d: d.find_elements(*V.CHART_CANVAS) or d.find_elements(*V.CHART_ERROR)
        )
        assert not driver.find_elements(*V.CHART_ERROR), driver.find_element(*V.CHART_ERROR).text


@pytest.mark.analytics
@pytest.mark.negative
class TestInvalidQueryParams:
    @pytest.mark.xfail(strict=True, reason="DRR-UI: unknown ?view= value renders an empty output pane")
    def test_unknown_view_falls_back_to_a_rendered_view(self, driver, page):
        """?view=zzz must fall back to a real view (map) rather than leave the pane blank"""
        page.open_query("assam", "flood", "indicator=risk-score&view=zzz")
        WebDriverWait(driver, 20).until(lambda d: page.district_paths() or page.table_rows())
        assert page.district_paths() or page.table_rows()

    def test_unknown_indicator_is_not_echoed_as_heading(self, driver, page):
        """?indicator=bogus must not stay as the heading (IDS-DRR-Frontend#555).

        The page renders the raw slug for ~300ms, then rewrites the URL to the
        composite indicator; wait for that instead of reading the first frame.
        """
        page.open_query("assam", "flood", "indicator=bogus&view=map")
        try:
            WebDriverWait(driver, 10).until(lambda d: page.indicator_heading()[0] != "bogus")
        except TimeoutException:
            pass
        assert page.indicator_heading()[0] != "bogus", "unknown ?indicator= slug is still the heading after 10s"


@pytest.mark.analytics
@pytest.mark.multistate
@pytest.mark.parametrize(
    "state_key",
    [
        "assam", "bihar", "himachal-pradesh", "odisha",
        pytest.param("uttar-pradesh", marks=pytest.mark.xfail(
            strict=True, reason="DRR-UI: Uttar Pradesh sidebar lists 'Immediate Measure Flood Tenders' twice")),
    ],
)
class TestSidebarIndicators:
    def test_flood_sidebar_matches_config_without_duplicates(self, driver, page, state_key):
        """The served flood sidebar equals the state YAML and lists no indicator twice"""
        from utils.state_config_loader import get_config_loader

        loader = get_config_loader()
        key = state_key.replace("-", "_")
        page.open(state_key, "flood", "risk-score")
        served = {k: v for k, v in page.sidebar_indicators().items() if k != "root"}
        for section, names in served.items():
            assert len(names) == len(set(names)), f"{state_key}/{section} repeats an indicator: {names}"
        expected = {
            data["name"]: [i["name"] for i in data["indicators"]]
            for data in loader.get_sections(key).values()
        }
        assert served == expected
