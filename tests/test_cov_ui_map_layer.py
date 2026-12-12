"""
Map base-layer switcher ("Change Layer": Light / Dark / Satellite) on the
flood and heat dashboards.

Run:
    pytest tests/test_cov_ui_map_layer.py -v
"""

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from locators.module_analytics_locators import AnalyticsViewLocators
from pages.module_analytics_page import ModuleAnalyticsPage
from utils import idsdrr_backend

ROOT = {"flood": "risk-score", "heat": "heat-risk-score"}


def _cases():
    return [(s, m) for s, mods in idsdrr_backend.states_modules().items() for m in mods][:4]


def _open_layers(driver):
    btn = driver.find_element(*AnalyticsViewLocators.CHANGE_LAYER)
    driver.execute_script("arguments[0].click()", btn)
    WebDriverWait(driver, 10).until(lambda d: "Satellite" in d.find_element(By.TAG_NAME, "main").text or
                                    any("Satellite" in e.text for e in d.find_elements(By.CSS_SELECTOR, "[role=dialog], [data-radix-popper-content-wrapper]")))


def _tiles(driver):
    return driver.execute_script("return [...document.querySelectorAll('.leaflet-tile-pane img')].map(i=>i.src)")


@pytest.mark.parametrize("state,module", _cases())
def test_change_layer_offers_light_dark_satellite(driver, state, module):
    """Change Layer lists the Light, Dark and Satellite base maps"""
    page = ModuleAnalyticsPage(driver)
    page.open(state, module, ROOT[module])
    page.wait_for_map()
    _open_layers(driver)
    text = driver.find_element(By.TAG_NAME, "body").text
    assert all(w in text for w in ("Light", "Dark", "Satellite"))


def test_choosing_satellite_swaps_the_base_tiles(driver):
    """Picking Satellite changes the tile source the map loads"""
    state, module = _cases()[0]
    page = ModuleAnalyticsPage(driver)
    page.open(state, module, ROOT[module])
    page.wait_for_map()
    WebDriverWait(driver, 20).until(lambda d: _tiles(d))
    before = set(_tiles(driver))
    _open_layers(driver)
    option = driver.find_element(By.XPATH, "//*[(self::label or self::button or self::span or self::div) and normalize-space()='Satellite']")
    driver.execute_script("arguments[0].click()", option)
    WebDriverWait(driver, 20).until(lambda d: set(_tiles(d)) != before)
