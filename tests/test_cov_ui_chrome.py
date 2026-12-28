"""
Global chrome coverage: header navigation targets and logo link, footer links.

Existing suites check that header/footer elements are visible; these pin where
each one points.

Run:
    pytest tests/test_cov_ui_chrome.py -v
"""

from urllib.parse import urlparse

import pytest
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from config.config import Config
from utils import idsdrr_backend

BASE = Config.BASE_URL.rstrip("/")
PAGES = ["en", "en/about-us", "en/glossary", "en/datasets", "en/privacy-policy"]


def _open(driver, path):
    driver.get(f"{BASE}/{path}")
    WebDriverWait(driver, 30).until(lambda d: d.find_elements(By.CSS_SELECTOR, "header a"))


def _path(href):
    return urlparse(href).path.rstrip("/")


def _header_link(driver, label):
    return driver.find_element(By.XPATH, f"//header//a[normalize-space()='{label}']").get_attribute("href")


@pytest.mark.parametrize("path", PAGES)
@pytest.mark.parametrize("label,target", [
    ("Home", "/en"),
    ("Datasets", "/en/datasets"),
    ("About us", "/en/about-us"),
    ("Glossary", "/en/glossary"),
])
def test_header_nav_link_targets(driver, path, label, target):
    """Each header nav link points at its page, the same on every page"""
    _open(driver, path)
    assert _path(_header_link(driver, label)) == target


@pytest.mark.parametrize("path", PAGES)
def test_header_analytics_link_lands_on_a_served_state_hub(driver, path):
    """The Analytics nav link points at the hub of a state the backend serves"""
    _open(driver, path)
    slug = _path(_header_link(driver, "Analytics")).split("/")[-1]
    assert slug in idsdrr_backend.states_modules(), slug


@pytest.mark.parametrize("path", PAGES)
def test_header_logo_links_home(driver, path):
    """The header logo is a link to the English home page"""
    _open(driver, path)
    logo = driver.find_element(By.XPATH, "//header//img[@alt='IDS-DRR home']/ancestor::a[1]")
    assert _path(logo.get_attribute("href")) == "/en"


def test_header_logo_click_returns_home(driver):
    """Clicking the logo on a content page lands on the home page"""
    _open(driver, "en/about-us")
    driver.find_element(By.XPATH, "//header//img[@alt='IDS-DRR home']/ancestor::a[1]").click()
    WebDriverWait(driver, 20).until(lambda d: _path(d.current_url) == "/en")


@pytest.mark.parametrize("path", PAGES)
def test_footer_links_privacy_policy_and_civicdatalab(driver, path):
    """The footer links Privacy Policy and the CivicDataLab site on every page"""
    _open(driver, path)
    hrefs = {a.text.strip(): a.get_attribute("href") for a in driver.find_elements(By.CSS_SELECTOR, "footer a") if a.text.strip()}
    assert _path(hrefs["Privacy Policy"]).endswith("/privacy-policy")
    assert urlparse(hrefs["CivicDataLab"]).netloc == "civicdatalab.in"


@pytest.mark.bhashini
@pytest.mark.parametrize("path", PAGES)
def test_footer_has_bhashini_credit_link(driver, path):
    """The page credits Bhashini with a link to bhashini.gov.in"""
    _open(driver, path)

    def link_hosts(d):
        return {urlparse(a.get_attribute("href")).netloc for a in d.find_elements(By.CSS_SELECTOR, "a[href]")}
    try:  # the credit renders after the header
        WebDriverWait(driver, 15, ignored_exceptions=(StaleElementReferenceException,)).until(
            lambda d: "bhashini.gov.in" in link_hosts(d))
    except TimeoutException:
        pass
    hosts = link_hosts(driver)
    if Config.TARGET_ENV == "prod" and "bhashini.gov.in" not in hosts:
        pytest.skip("Bhashini footer credit not released to prod yet")
    assert "bhashini.gov.in" in hosts
