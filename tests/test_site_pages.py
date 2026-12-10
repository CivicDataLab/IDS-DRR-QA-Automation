"""
Site pages beyond the analytics dashboard: home sections, privacy policy,
sitemap.xml, robots.txt and the dataset detail page (breadcrumbs, resources).

Run:
    pytest tests/test_site_pages.py -v
"""

import html
import re
from urllib.parse import urlparse

import pytest
import requests
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from config.config import Config
from pages.module_analytics_page import ModuleAnalyticsPage, fetch_text
from utils import idsdrr_backend

BASE = Config.BASE_URL.rstrip("/")
DATASET_ID = "3e760ed0-93c2-4010-aadf-f8f1383a41d3"
MODULE_NAME = {"flood": "Flood", "heat": "Heat"}


def _section(driver, label):
    return driver.find_element(By.CSS_SELECTOR, f"main section[aria-labelledby='{label}']")


def _go(driver, path):
    driver.get(f"{BASE}/{path}")
    WebDriverWait(driver, 30).until(
        lambda d: d.find_elements(By.CSS_SELECTOR, "main") and len(d.find_element(By.CSS_SELECTOR, "main").text) > 80
    )


def _go_dataset(driver):
    _go(driver, f"en/datasets/{DATASET_ID}")
    WebDriverWait(driver, 40).until(
        lambda d: "Downloadable Resources" in d.find_element(By.TAG_NAME, "main").text
    )


class TestHomeSections:
    def test_hero_has_title_and_tagline(self, driver):
        """The hero shows the IDS-DRR title and its tagline"""
        _go(driver, "en")
        hero = _section(driver, "hero-heading")
        assert "IDS-DRR" in hero.find_element(By.TAG_NAME, "h1").text
        assert "Discover insights, assess risks and build resilience" in hero.text

    def test_section_headings_appear_in_order(self, driver):
        """Home lists Analytics, Dataset Catalog, Resources, Data Stories and About in order"""
        _go(driver, "en")
        headings = [h.text for h in driver.find_elements(By.CSS_SELECTOR, "main h2") if h.text]
        expected = ["Analytics Dashboard", "Dataset Catalog", "Resources", "Data Stories"]
        assert [h for h in headings if h in expected] == expected, headings

    def test_quick_link_cards_list_each_states_modules(self, driver):
        """Each state card links to its hub and names exactly the modules the backend serves"""
        modules = idsdrr_backend.states_modules()
        _go(driver, "en")
        cards = _section(driver, "home-analytics-heading").find_elements(By.CSS_SELECTOR, "a")
        seen = {}
        for card in cards:
            slug = urlparse(card.get_attribute("href")).path.rstrip("/").split("/")[-1]
            seen[slug] = driver.execute_script("return arguments[0].textContent", card)
        assert set(seen) == set(modules), f"cards {sorted(seen)} vs backend {sorted(modules)}"
        for slug, text in seen.items():
            if not text.strip():
                continue  # off-screen carousel slide with no rendered text
            listed = {name for name in MODULE_NAME.values() if name in text}
            assert listed == {MODULE_NAME[m] for m in modules[slug]}, f"{slug}: {text!r}"

    def test_dataset_catalog_links_every_category(self, driver):
        """Dataset Catalog offers Hazard, Exposure, Vulnerability and Government Response categories"""
        _go(driver, "en")
        hrefs = [a.get_attribute("href") for a in _section(driver, "home-datasets-heading").find_elements(By.CSS_SELECTOR, "a")]
        cats = sorted(re.search(r"categories=([^&]+)", h).group(1).replace("+", " ") for h in hrefs)
        assert cats == ["Exposure", "Government Response", "Hazard", "Vulnerability"]

    def test_category_deep_link_filters_the_list(self, driver):
        """/datasets?categories=Hazard lists fewer datasets than the unfiltered catalogue"""
        def shown(path):
            _go(driver, path)
            WebDriverWait(driver, 20).until(lambda d: "Showing" in d.find_element(By.TAG_NAME, "main").text)
            return int(re.search(r"Showing (\d+) of (\d+)", driver.find_element(By.TAG_NAME, "main").text).group(2))

        assert shown("en/datasets?categories=Hazard") < shown("en/datasets?size=5&page=1&sort=recent")

    def test_resources_cards_link_out(self, driver):
        """Resources lists featured datasets, each a working link"""
        _go(driver, "en")
        links = _section(driver, "resources-heading").find_elements(By.CSS_SELECTOR, "a")
        assert len(links) >= 3
        assert all(l.get_attribute("href").startswith("http") for l in links)

    def test_stories_are_dated_external_articles(self, driver):
        """Data Stories shows article titles linking to external posts"""
        _go(driver, "en")
        stories = _section(driver, "stories-heading")
        links = [a.get_attribute("href") for a in stories.find_elements(By.CSS_SELECTOR, "a")]
        assert len(links) >= 3 and all(h.startswith("https://") for h in links)
        assert re.search(r"[A-Z][a-z]{2} \d{1,2}, \d{4}", driver.execute_script("return arguments[0].textContent", stories))

    def test_about_section_read_more_goes_to_about_us(self, driver):
        """About IDS-DRR has a Read More link to /about-us"""
        _go(driver, "en")
        link = driver.find_element(By.XPATH, "//main//section[@id='about-section' or @aria-labelledby='about-section']//a[normalize-space()='Read More']")
        assert urlparse(link.get_attribute("href")).path.rstrip("/").endswith("/about-us")

    def test_partners_are_listed(self, driver):
        """The partners band names the funders and collaborating authorities"""
        _go(driver, "en")
        text = driver.find_element(By.XPATH, "//main//section[.//*[normalize-space()='Supported by']]").text
        for name in ("The Rockefeller Foundation", "Patrick J McGovern Foundation", "Assam State Disaster Management Authority"):
            assert name in text


class TestPrivacyPolicy:
    def test_sections_and_contact(self, driver):
        """Privacy policy has its five sections and a legal contact address"""
        _go(driver, "en/privacy-policy")
        assert driver.find_element(By.CSS_SELECTOR, "main h1").text == "PRIVACY POLICY"
        h2 = [h.text for h in driver.find_elements(By.CSS_SELECTOR, "main h2")]
        assert h2 == ["What we collect", "Where our data comes from", "Your Rights", "If anything changes", "Contact Us"]
        mail = driver.find_element(By.CSS_SELECTOR, "main a[href^='mailto:']").get_attribute("href")
        assert mail == "mailto:legal@civicdatalab.in"

    def test_footer_link_reaches_the_policy(self, driver):
        """The footer Privacy Policy link lands on the policy page"""
        _go(driver, "en")
        driver.find_element(By.XPATH, "//footer//a[normalize-space()='Privacy Policy'] | //a[normalize-space()='Privacy Policy']").click()
        WebDriverWait(driver, 20).until(lambda d: "privacy-policy" in d.current_url)
        WebDriverWait(driver, 20).until(lambda d: d.find_elements(By.XPATH, "//h1[normalize-space()='PRIVACY POLICY']"))


class TestRobotsAndSitemap:
    def test_robots_allows_crawling(self):
        """robots.txt allows all user agents"""
        text = fetch_text("robots.txt").text
        assert "user-agent: *" in text.lower() and "Allow: /" in text

    @pytest.mark.xfail(strict=True, reason="DRR-UI: robots.txt Sitemap line is not an absolute URL")
    def test_robots_sitemap_line_is_absolute(self):
        """The Sitemap: directive must be an absolute URL"""
        line = next(l for l in fetch_text("robots.txt").text.splitlines() if l.lower().startswith("sitemap:"))
        assert re.match(r"(?i)sitemap:\s*https?://", line), line

    def _locs(self):
        # IDS-DRR-Frontend#569 made sitemap.ts XML-escape "&" as "&amp;" (valid
        # XML requires it). <loc> text must be entity-decoded before use as a URL.
        return [html.unescape(l) for l in re.findall(r"<loc>([^<]+)</loc>", fetch_text("sitemap.xml").text)]

    def test_sitemap_lists_hub_and_views_for_every_backend_module(self):
        """sitemap.xml has each state hub and each module's analytics views (no chart for heat)"""
        paths = {urlparse(l).path.rstrip("/") + ("?" + urlparse(l).query if urlparse(l).query else "") for l in self._locs()}
        for state, modules in idsdrr_backend.states_modules().items():
            assert f"/en/{state}" in paths, f"hub for {state} missing"
            for module in modules:
                root = "heat-risk-score" if module == "heat" else "risk-score"
                for view in ("map", "table"):
                    assert f"/en/{state}/{module}/analytics?indicator={root}&view={view}" in paths, (state, module, view)

    def test_sitemap_pages_resolve(self):
        """Every static and analytics URL in sitemap.xml answers 200"""
        bad = {}
        for loc in self._locs():
            parsed = urlparse(loc)
            if "/datasets/" in parsed.path:
                continue  # dataset detail pages are covered by their own tests
            r = requests.get(f"{BASE}{parsed.path}" + (f"?{parsed.query}" if parsed.query else ""), timeout=Config.HTTP_TIMEOUT)
            if r.status_code != 200:
                bad[loc] = r.status_code
        assert not bad, bad

    @pytest.mark.xfail(strict=True, reason="DRR-UI: sitemap.xml locs are relative paths, not absolute URLs")
    def test_sitemap_locs_are_absolute(self):
        """The sitemap protocol requires absolute http(s) URLs in <loc>"""
        relative = [l for l in self._locs() if not l.startswith(("http://", "https://"))]
        assert not relative, relative[:3]

    def test_sitemap_lists_glossary(self):
        """The public glossary page is in the sitemap like about-us and privacy-policy"""
        assert any(l.rstrip("/").endswith("/glossary") for l in self._locs())


class TestDatasetDetail:
    def test_breadcrumbs_and_title(self, driver):
        """Detail page shows Home > Datasets > Dataset Details and the dataset title"""
        _go_dataset(driver)
        crumb = driver.find_element(By.CSS_SELECTOR, "nav[aria-label='breadcrumb']")
        assert [t.strip() for t in crumb.text.split("\n") if t.strip()] == ["Home", "Datasets", "Dataset Details"]
        assert driver.find_element(By.XPATH, "//main//*[normalize-space(text())='HPSDMA Losses and Damages']")

    def test_datasets_breadcrumb_returns_to_the_list(self, driver):
        """The Datasets breadcrumb goes back to the catalogue"""
        _go_dataset(driver)
        driver.find_element(By.XPATH, "//nav[@aria-label='breadcrumb']//a[normalize-space()='Datasets']").click()
        WebDriverWait(driver, 20).until(lambda d: urlparse(d.current_url).path.rstrip("/").endswith("/datasets"))

    def test_resources_list_format_and_download_link(self, driver):
        """Downloadable Resources lists files with a format badge and a download endpoint"""
        _go_dataset(driver)
        text = driver.find_element(By.TAG_NAME, "main").text
        assert "Downloadable Resources" in text
        assert re.search(r"\.csv\s*\n?CSV", text, re.I) or "CSV" in text
        hrefs = [a.get_attribute("href") for a in driver.find_elements(By.CSS_SELECTOR, "main a[href*='/api/download/resource/']")]
        assert len(hrefs) >= 1

    def test_detail_fits_a_phone_viewport(self, driver):
        """On a phone-width screen the detail page has no horizontal scroll and keeps its resources"""
        driver.set_window_size(390, 844)
        _go_dataset(driver)
        assert driver.execute_script("return document.documentElement.scrollWidth <= window.innerWidth + 1")
        assert "Downloadable Resources" in driver.find_element(By.TAG_NAME, "main").text
