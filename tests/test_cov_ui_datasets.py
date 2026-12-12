"""
Dataset catalogue facets: Geography, Source, Categories, Tags, Formats,
Last Updated, plus Reset. test_dataset.py only exercises the Source facet.

Run:
    pytest tests/test_cov_ui_datasets.py -v
"""

import re

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from config.config import Config

URL = f"{Config.BASE_URL.rstrip('/')}/en/datasets?size=5&page=1&sort=recent"
FACETS = ["Geography", "Last Updated", "Source", "Categories", "Tags", "Formats"]


def _total(driver):
    def read(d):
        m = re.search(r"Showing \d+ of (\d+)", d.find_element(By.TAG_NAME, "main").text)
        return int(m.group(1)) if m else None
    return WebDriverWait(driver, 30).until(read)


def _open(driver):
    driver.get(URL)
    return _total(driver)


def _click(driver, el):
    driver.execute_script("arguments[0].click()", el)


@pytest.mark.parametrize("facet", FACETS)
def test_facet_is_offered(driver, facet):
    """The filter column offers each facet"""
    _open(driver)
    found = driver.find_elements(By.XPATH, f"//main//button[normalize-space()='{facet}'] | //main//*[@id='{facet}']")
    if not found and facet == "Last Updated" and Config.TARGET_ENV == "prod":
        pytest.skip("Last Updated facet not released to prod yet")
    assert found, facet


@pytest.mark.parametrize("facet", ["Categories", "Formats"])
def test_selecting_a_facet_value_narrows_results_and_reset_restores(driver, facet):
    """Ticking a value narrows the catalogue; Reset brings back the full count"""
    total = _open(driver)
    box = driver.find_element(By.CSS_SELECTOR, f"fieldset#{facet.lower()} button[role='checkbox']")
    _click(driver, box)
    _click(driver, driver.find_element(By.XPATH, "//main//button[normalize-space()='Filter']"))
    WebDriverWait(driver, 30).until(lambda d: _total(d) < total)
    _click(driver, driver.find_element(By.XPATH, "//main//button[normalize-space()='Reset']"))
    WebDriverWait(driver, 30).until(lambda d: _total(d) == total)
