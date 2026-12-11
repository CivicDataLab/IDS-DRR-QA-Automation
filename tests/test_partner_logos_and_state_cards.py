"""Footer partner logos and the state quick-link cards (2026-12-10 release).

- ids-drr-india-branding#68: the footer shows the OSDMA logo beside CivicDataLab on every page,
  on preview only. Production must never show it (decided 2026-12-11).
- IDS-DRR-Frontend#573: a state that is not live yet keeps the same card as a live state
  (icon, size) but is labelled "<State>, Coming Soon" and is not a link.
"""
import re

import pytest
import requests

from config.config import Config
from locators.common_locators import FooterLocators
from pages.common_page import CommonPage

BASE = Config.BASE_URL.rstrip("/")
KNOWN_SLUGS = ["assam", "bihar", "himachal-pradesh", "odisha", "uttar-pradesh"]
COMING_SOON = [s for s in KNOWN_SLUGS if not Config.state_is_visible(s)]
FOOTER_PAGES = ["/en", "/en/datasets", "/en/about-us", "/en/assam/flood/analytics"]


def _name(slug):
    return slug.replace("-", " ").title()


def _home():
    return requests.get(BASE + "/en", timeout=Config.HTTP_TIMEOUT).text


@pytest.mark.parametrize("path", FOOTER_PAGES)
def test_footer_partner_logos_on_every_page(driver, path):
    driver.set_window_size(1366, 900)
    driver.get(BASE + path)
    page = CommonPage(driver)
    assert page.is_footer_logo_visible("cdl"), f"CivicDataLab logo missing from the footer on {path}"
    if Config.TARGET_ENV == "prod":
        assert not driver.find_elements(*FooterLocators.OSDMA_LOGO), f"OSDMA footer logo must never ship to production ({path})"
    else:
        assert page.is_footer_logo_visible("osdma"), f"OSDMA logo missing from the footer on {path}"


@pytest.mark.parametrize("slug", COMING_SOON or [pytest.param(None, marks=pytest.mark.skip(reason="every state is live here"))])
def test_coming_soon_card_matches_live_cards(slug):
    html = _home()
    label = f"{_name(slug)}, Coming Soon"
    m = re.search(r'<(\w+)([^>]*aria-label="%s"[^>]*)>' % re.escape(label), html)
    assert m, f"no card labelled {label!r} on the home page"
    assert m.group(1) != "a", "a coming-soon card must not be a link"
    card_class = re.search(r'class="([^"]*)"', m.group(2)).group(1)
    live = re.search(r'aria-label="Assam"[^>]*>\s*<div class="([^"]*)"', html)
    assert live, "live Assam card not found to compare against"
    assert card_class.split() == live.group(1).split(), "coming-soon card differs in size/layout from a live card"
    assert "stateIcon" in html[m.end():m.end() + 400], "coming-soon card has no state icon"


def test_only_hidden_states_are_coming_soon():
    labelled = set(re.findall(r'aria-label="([^"]+), Coming Soon"', _home()))
    assert labelled == {_name(s) for s in COMING_SOON}
