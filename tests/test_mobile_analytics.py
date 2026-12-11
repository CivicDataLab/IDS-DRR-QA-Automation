"""
Mobile analytics layout (<1023px): bottom view bar, More menu, filter drawer
and the district detail card. Desktop sidebar must not be shown.

Run:
    pytest tests/test_mobile_analytics.py -v
"""

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from locators.module_analytics_locators import AnalyticsViewLocators as V
from locators.module_analytics_locators import DetailPaneLocators, MobileAnalyticsLocators as M
from pages.module_analytics_page import ModuleAnalyticsPage

pytestmark = [pytest.mark.responsive, pytest.mark.analytics]


class MobileAnalytics(ModuleAnalyticsPage):
    """The mobile layout has no desktop indicator heading; wait for the bottom bar instead."""

    def open(self, state_slug, module_slug, indicator, view="map"):
        self._expanded = set()
        self.open_query(state_slug, module_slug, f"indicator={indicator}&view={view}", wait_heading=False)
        WebDriverWait(self.driver, 25).until(lambda d: _visible(d, M.BAR_MORE))


@pytest.fixture
def mobile(driver):
    driver.set_window_size(390, 844)
    return MobileAnalytics(driver)


def _visible(driver, locator):
    return [e for e in driver.find_elements(*locator) if e.is_displayed()]


def _tap(driver, locator):
    _visible(driver, locator)[0].click()


class TestBottomBar:
    def test_flood_bar_offers_map_chart_table_more(self, driver, mobile):
        """Flood shows Map, Chart, Table and More in the bottom bar"""
        mobile.open("assam", "flood", "risk-score")
        for locator in (M.BAR_MAP, M.BAR_CHART, M.BAR_TABLE, M.BAR_MORE):
            assert _visible(driver, locator), f"{locator} missing from the mobile bar"

    def test_heat_bar_has_no_chart(self, driver, mobile):
        """Heat shows Map, Table and More; Chart is switched off for the module"""
        mobile.open("assam", "heat", "heat-risk-score")
        assert _visible(driver, M.BAR_MAP) and _visible(driver, M.BAR_TABLE) and _visible(driver, M.BAR_MORE)
        assert not _visible(driver, M.BAR_CHART)

    def test_desktop_sidebar_is_hidden(self, driver, mobile):
        """The desktop sidebar (state picker, actions) is not visible on mobile"""
        mobile.open("assam", "flood", "risk-score")
        assert not [a for a in driver.find_elements(*V.SIDEBAR) if a.is_displayed()]

    def test_bar_switches_views(self, driver, mobile):
        """Tapping Table, Chart and Map rewrites ?view= and renders that view"""
        mobile.open("assam", "flood", "risk-score")
        _tap(driver, M.BAR_TABLE)
        WebDriverWait(driver, 15).until(lambda d: mobile.query().get("view") == "table")
        mobile.wait_for_table()
        assert mobile.table_rows()
        _tap(driver, M.BAR_CHART)
        WebDriverWait(driver, 15).until(lambda d: mobile.query().get("view") == "chart")
        _tap(driver, M.BAR_MAP)
        WebDriverWait(driver, 15).until(lambda d: mobile.query().get("view") == "map")
        assert mobile.wait_for_map() > 0


class TestMoreMenu:
    def test_more_offers_share_and_download_report(self, driver, mobile):
        """More opens a drawer with Share and Download Report"""
        mobile.open("assam", "flood", "risk-score")
        _tap(driver, M.BAR_MORE)
        WebDriverWait(driver, 10).until(lambda d: _visible(d, M.DIALOG))
        labels = [b.text.split("\n")[0] for b in driver.find_elements(*M.DIALOG_ACTIONS)]
        assert labels == ["Share", "Download Report"]


class TestFilterDrawer:
    def test_filter_drawer_lists_the_filters(self, driver, mobile):
        """The Filter button opens a drawer with District, Revenue-circle, Month, Clear All and Apply"""
        mobile.open("assam", "flood", "risk-score")
        _tap(driver, M.FILTER_BUTTON)
        # the dialog is visible before its content renders; wait for text, not just the node
        text = WebDriverWait(driver, 10).until(lambda d: next((e.text for e in _visible(d, M.DIALOG) if e.text.strip()), None))
        for expected in ("Filters", "District", "Revenue-circle", "Month", "Clear All", "Apply"):
            assert expected in text, f"{expected!r} missing from the filter drawer: {text!r}"

    def test_apply_closes_the_drawer(self, driver, mobile):
        """Apply dismisses the filter drawer"""
        mobile.open("assam", "flood", "risk-score")
        _tap(driver, M.FILTER_BUTTON)
        WebDriverWait(driver, 10).until(lambda d: _visible(d, M.DIALOG))
        driver.find_element(By.XPATH, "//*[@role='dialog']//button[normalize-space()='Apply']").click()
        WebDriverWait(driver, 10).until(lambda d: not _visible(d, M.DIALOG))


class TestMobileDetail:
    def test_district_tap_shows_detail_and_close_hides_it(self, driver, mobile):
        """Tapping a district shows its detail card and Close details removes it"""
        mobile.open("assam", "flood", "risk-score")
        mobile.open_district_detail(3)
        assert "indicators contributing to" in mobile.main_text()
        driver.execute_script("arguments[0].click()", driver.find_element(*DetailPaneLocators.CLOSE))
        WebDriverWait(driver, 10).until(lambda d: " DISTRICT" not in mobile.main_text())
