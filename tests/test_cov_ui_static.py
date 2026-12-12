"""
Static pages: About us, Glossary links and ordering, per-page share metadata.

Run:
    pytest tests/test_cov_ui_static.py -v
"""

import re
from urllib.parse import urlparse

import pytest
import requests
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from config.config import Config
from utils import idsdrr_backend

BASE = Config.BASE_URL.rstrip("/")
META_PAGES = ["en", "en/about-us", "en/glossary", "en/datasets", "en/privacy-policy", "en/assam"]


def _main_text(driver, path, marker):
    driver.get(f"{BASE}/{path}")
    WebDriverWait(driver, 30).until(lambda d: marker in d.find_element(By.TAG_NAME, "main").text)


def _meta(html, attr, name):
    m = re.search(rf'<meta {attr}="{name}" content="([^"]*)"', html)
    return m.group(1) if m else ""


@pytest.mark.parametrize("path", META_PAGES)
def test_page_has_description_and_open_graph_tags(path):
    """Every page ships a description plus og:title and og:description for link previews"""
    r = requests.get(f"{BASE}/{path}", timeout=Config.HTTP_TIMEOUT)
    assert r.status_code == 200
    assert len(_meta(r.text, "name", "description")) > 40
    assert _meta(r.text, "property", "og:title")
    assert len(_meta(r.text, "property", "og:description")) > 40


class TestAboutUs:
    def test_sections_appear_in_order(self, driver):
        """About us lists Introducing, Collaborating partner, Supported By, Created by, Past Collaborators"""
        _main_text(driver, "en/about-us", "Past Collaborators")
        headings = [h.text for h in driver.find_elements(By.CSS_SELECTOR, "main h1, main h2")]
        want = ["Introducing IDS-DRR", "Collaborating partner", "Supported By", "Created by", "Past Collaborators"]
        assert [h for h in headings if h in want] == want, headings

    def test_collaborating_partners_are_the_visible_states_authorities(self, driver):
        """A state disaster management authority is named for each served state with a partner"""
        served = set(idsdrr_backend.states_modules())
        _main_text(driver, "en/about-us", "Collaborating partner")
        text = driver.find_element(By.TAG_NAME, "main").text
        names = {"assam": "Assam State Disaster Management Authority",
                 "himachal-pradesh": "Himachal Pradesh State Disaster Management Authority",
                 "odisha": "Odisha State Disaster Management Authority"}
        for slug, name in names.items():
            if slug in served and Config.state_is_visible(slug):
                assert name in text, name

    def test_funders_and_creator_link_out(self, driver):
        """Rockefeller Foundation and CivicDataLab are links to their own sites"""
        _main_text(driver, "en/about-us", "Created by")
        hosts = {urlparse(a.get_attribute("href")).netloc.replace("www.", "") for a in driver.find_elements(By.CSS_SELECTOR, "main a")}
        assert {"rockefellerfoundation.org", "civicdatalab.in"} <= hosts


class TestGlossaryLinks:
    def test_documentation_links_point_at_readthedocs(self, driver):
        """The glossary links the user guide and the architecture overview"""
        _main_text(driver, "en/glossary", "Hazard")
        hrefs = [a.get_attribute("href") for a in driver.find_elements(By.CSS_SELECTOR, "main a")]
        assert any(h.startswith("https://ids-drr-user.readthedocs.io") for h in hrefs), hrefs
        assert any(h.startswith("https://ids-drr.readthedocs.io") for h in hrefs), hrefs

    def test_terms_are_alphabetical(self, driver):
        """Glossary terms are listed A to Z"""
        _main_text(driver, "en/glossary", "Hazard")
        terms = driver.execute_script(
            "return [...document.querySelectorAll('main')].flatMap(m=>m.innerText.split('\\n'))")
        known = [t for t in dict.fromkeys(terms) if t in {"Access to Infrastructure", "Exposure", "Hazard", "Resilience", "Vulnerability"}]
        assert known == sorted(known) and len(known) >= 4, known
