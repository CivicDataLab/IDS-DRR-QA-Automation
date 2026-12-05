"""
Output/detail pane: what a user sees after clicking a district on the map.

Composite indicator -> district name, period, risk label, the contributing
sections and a documentation link. Leaf indicator -> value with unit, the
indicator description and a link to the source dataset.

Run:
    pytest tests/test_detail_pane.py -v
"""

import re

import pytest
from selenium.webdriver.common.by import By

from locators.module_analytics_locators import DetailPaneLocators
from pages.module_analytics_page import ModuleAnalyticsPage

CASES = [
    ("assam", "flood", "risk-score", "Composite Flood Risk"),
    ("odisha", "flood", "risk-score", "Composite Flood Risk"),
    ("assam", "heat", "heat-risk-score", "Composite Heat Risk"),
    ("odisha", "heat", "heat-risk-score", "Composite Heat Risk"),
]
LEAF = {
    "flood": ("Mean Elevation", "Explore Source Data"),
    "heat": ("Extreme Heat Days", "Read the Documentation"),
}
PERIOD = re.compile(r"(Calculated for|Cumulative (?:for the financial year )?(?:until|till)) [A-Z][a-z]{2} \d{4}")


@pytest.fixture
def page(driver):
    return ModuleAnalyticsPage(driver)


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("state_key,module,root,root_title", CASES)
class TestCompositeDetail:
    def _open_detail(self, page, state_key, module, root):
        page.open(state_key, module, root, view="map")
        page.click_district(3)
        return page.detail_text()

    def test_detail_shows_district_period_risk_and_contributors(self, driver, page, state_key, module, root, root_title):
        """Clicking a district opens its name, period, a risk label and the contributing sections"""
        text = self._open_detail(page, state_key, module, root)
        assert re.search(r"\b[A-Z][A-Z .'-]+ DISTRICT\b", text), f"no district heading in: {text[-600:]}"
        assert PERIOD.search(text), f"no period line in: {text[-600:]}"
        assert root_title in text
        assert any(r in text for r in DetailPaneLocators.RISK_WORDS), "no risk label in the detail pane"
        assert f"indicators contributing to {root_title}" in text
        for section in ("Hazard", "Exposure", "Vulnerability", "Government Response"):
            assert section in text.split("contributing to")[-1], f"contributor {section!r} missing"

    def test_detail_has_documentation_link(self, driver, page, state_key, module, root, root_title):
        """The composite detail links to the documentation"""
        self._open_detail(page, state_key, module, root)
        link = driver.find_element(*DetailPaneLocators.DOC_LINK)
        assert link.get_attribute("href").startswith("http")

    def test_click_records_district_in_url(self, driver, page, state_key, module, root, root_title):
        """The selected district is deep-linkable through district-code"""
        self._open_detail(page, state_key, module, root)
        assert page.query().get("district-code"), f"URL lost the selection: {driver.current_url}"

    def test_close_hides_the_detail(self, driver, page, state_key, module, root, root_title):
        """Close details removes the district card"""
        self._open_detail(page, state_key, module, root)
        driver.find_element(*DetailPaneLocators.CLOSE).click()
        page.wait_for_map()
        assert "DISTRICT" not in page.main_text()


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("state_key,module,root,root_title", CASES[:1] + CASES[2:3])
class TestLeafDetail:
    def test_leaf_indicator_detail_has_value_and_link(self, driver, page, state_key, module, root, root_title):
        """A leaf indicator's detail shows a value and its source (flood) or documentation (heat) link"""
        leaf, link_text = LEAF[module]
        page.open(state_key, module, root, view="map")
        page.select_indicator(leaf)
        page.wait_for_heading(leaf)
        page.open_district_detail(3)
        text = page.main_text()
        assert re.search(r"\bDISTRICT\b", text)
        assert re.search(r"\d", text.split("DISTRICT")[-1]), "no value shown for the selected district"
        link = driver.find_element(By.XPATH, f"//main//a[normalize-space()='{link_text}']")
        assert link.get_attribute("href").startswith("http")
