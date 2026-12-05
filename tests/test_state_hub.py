"""
State hub (/<state>): one card per backend module, stats, Explore links.

Module cards must match the backend's getStates modules for the state, so a
new module or state does not break these.

Run:
    pytest tests/test_state_hub.py -v
"""

import re

import pytest
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from locators.common_locators import HeaderLocators
from locators.module_analytics_locators import ModuleAnalyticsLocators, StateHubLocators
from pages.common_page import CommonPage
from pages.module_analytics_page import HubPage, ModuleAnalyticsPage
from utils import idsdrr_backend

ROOT = {"flood": "risk-score", "heat": "heat-risk-score"}
MODULE_TITLE = {"flood": "Flood", "heat": "Heat"}


@pytest.fixture(scope="module")
def modules_by_state():
    return idsdrr_backend.states_modules()


def _state_slugs():
    return ["assam", "bihar", "himachal-pradesh", "odisha", "uttar-pradesh"]


@pytest.mark.multistate
@pytest.mark.flow
@pytest.mark.parametrize("state_key", _state_slugs())
class TestStateHubCards:
    def test_heading_names_the_state(self, driver, state_key):
        """Hub heading reads '<State> Analytics Dashboards'"""
        hub = HubPage(driver)
        hub.open(state_key)
        expected = state_key.replace("-", " ")
        assert hub.heading().lower() == f"{expected} analytics dashboards"

    def test_one_card_per_backend_module(self, driver, state_key, modules_by_state):
        """Hub shows exactly the modules the backend serves for the state"""
        hub = HubPage(driver)
        hub.open(state_key)
        expected = [MODULE_TITLE[m] for m in modules_by_state[state_key]]
        assert sorted(hub.card_titles()) == sorted(expected)

    def test_explore_links_target_module_analytics_with_root_indicator(self, driver, state_key, modules_by_state):
        """Each Explore link opens /<state>/<module>/analytics on the module's root indicator"""
        hub = HubPage(driver)
        hub.open(state_key)
        hrefs = sorted(hub.explore_hrefs())
        expected = sorted(
            f"/{state_key}/{m}/analytics?indicator={ROOT[m]}&view=map" for m in modules_by_state[state_key]
        )
        paths = sorted(re.sub(r"^https?://[^/]+(/en)?", "", h) for h in hrefs)
        assert paths == expected

    def test_cards_show_region_count_stat(self, driver, state_key):
        """Each card carries an 'Insights across N regions' tag with N > 0"""
        hub = HubPage(driver)
        hub.open(state_key)
        WebDriverWait(driver, 20).until(
            lambda d: any("Insights across" in t for t in hub.stat_tags())
        )
        counts = [int(m.group(1)) for t in hub.stat_tags() if (m := re.search(r"across (\d+) regions", t))]
        assert counts and all(c > 0 for c in counts), hub.stat_tags()


@pytest.mark.flow
class TestStateHubNavigation:
    def test_explore_opens_a_rendered_dashboard(self, driver):
        """Clicking Explore on the first card lands on a working analytics page"""
        hub = HubPage(driver)
        hub.open("odisha")
        driver.find_elements(*StateHubLocators.EXPLORE_LINKS)[0].click()
        page = ModuleAnalyticsPage(driver)
        WebDriverWait(driver, 20).until(EC.visibility_of_element_located(ModuleAnalyticsLocators.INDICATOR_TITLE))
        assert "/odisha/flood/analytics" in driver.current_url
        assert page.wait_for_map() > 0

    def test_analytics_nav_link_lands_on_hub(self, driver):
        """The header Analytics link opens a state hub, not a dead route"""
        assert CommonPage(driver).click(HeaderLocators.ANALYTICS_LINK, "Analytics")
        WebDriverWait(driver, 15).until(lambda d: re.search(r"/en/[a-z-]+$", d.current_url))
        assert HubPage(driver).heading().endswith("Analytics Dashboards")
