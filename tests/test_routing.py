"""
Route table of the module-aware frontend: valid combinations, 404s, redirects
and the 404 page itself.

Status-code checks use plain HTTP (no browser); the 404 page content is checked
in a browser. Valid state/module pairs come from the backend's getStates.

Run:
    pytest tests/test_routing.py -v
"""

import pytest
import requests

from config.config import Config
from pages.module_analytics_page import NotFoundPage, fetch_text
from utils import idsdrr_backend

BASE = Config.BASE_URL.rstrip("/")
ROOT = {"flood": "risk-score", "heat": "heat-risk-score"}


def _valid_pairs():
    return [
        (state, module)
        for state, modules in idsdrr_backend.states_modules().items()
        for module in modules
    ]


@pytest.fixture(scope="module")
def valid_pairs():
    return _valid_pairs()


@pytest.mark.flow
class TestAnalyticsRoutes:
    def test_every_backend_module_route_is_served(self, valid_pairs):
        """/en/<state>/<module>/analytics is 200 for every state/module the backend serves"""
        bad = {}
        for state, module in valid_pairs:
            r = fetch_text(f"en/{state}/{module}/analytics?indicator={ROOT[module]}&view=map")
            if r.status_code != 200:
                bad[f"{state}/{module}"] = r.status_code
        assert not bad, f"module routes not served: {bad}"

    @pytest.mark.negative
    @pytest.mark.parametrize("module", ["flood", "heat", "drought"])
    def test_unknown_state_module_route_is_404(self, module):
        """/en/<unknown state>/<module>/analytics is 404"""
        assert fetch_text(f"en/atlantis/{module}/analytics").status_code == 404

    @pytest.mark.negative
    def test_unknown_module_is_404(self, valid_pairs):
        """/en/<state>/<unknown module>/analytics is 404"""
        state = valid_pairs[0][0]
        assert fetch_text(f"en/{state}/drought/analytics").status_code == 404

    @pytest.mark.negative
    def test_state_without_a_module_is_404(self, valid_pairs):
        """A module the backend does not list for the state is 404 for every such combination"""
        served = set(valid_pairs)
        missing = [
            (s, m) for s in {s for s, _ in valid_pairs} for m in ROOT if (s, m) not in served
        ]
        if not missing:
            pytest.skip("every state has every module")
        wrong = {
            f"{s}/{m}": fetch_text(f"en/{s}/{m}/analytics?indicator={ROOT[m]}&view=map").status_code
            for s, m in missing
        }
        assert all(code == 404 for code in wrong.values()), wrong

    def test_old_state_analytics_url_redirects_to_hub(self, valid_pairs):
        """The pre-module URL /en/<state>/analytics redirects to the state hub"""
        state = valid_pairs[0][0]
        r = fetch_text(f"en/{state}/analytics", allow_redirects=False)
        assert r.status_code in (301, 302, 307, 308)
        assert r.headers["location"].rstrip("/").endswith(f"/en/{state}")

    def test_locale_less_url_redirects_to_english(self, valid_pairs):
        """/<state> without a locale redirects into /en/"""
        state = valid_pairs[0][0]
        r = fetch_text(state, allow_redirects=False)
        assert r.status_code in (301, 302, 307, 308)
        assert f"/en/{state}" in r.headers["location"]


@pytest.mark.negative
class TestUnknownRoutes:
    def test_unknown_path_is_404(self):
        """A path that matches nothing returns HTTP 404"""
        assert fetch_text("en/this/does/not/exist").status_code == 404

    @pytest.mark.xfail(strict=True, reason="DRR-UI: unknown state hub returns HTTP 200 instead of 404")
    def test_unknown_state_hub_is_404(self):
        """/en/<unknown state> must be a real 404 (it renders the 404 page with status 200)"""
        assert fetch_text("en/atlantis").status_code == 404

    @pytest.mark.xfail(strict=True, reason="DRR-UI: unknown state hub is indexable (no noindex)")
    def test_unknown_state_hub_is_not_indexable(self):
        """The not-found view for an unknown state must carry noindex like other 404s"""
        r = fetch_text("en/atlantis")
        assert "noindex" in r.text.lower()

    def test_other_404s_are_noindex(self):
        """Real 404s ask crawlers not to index them"""
        assert "noindex" in fetch_text("en/this/does/not/exist").text.lower()


@pytest.mark.negative
class TestNotFoundPage:
    @pytest.mark.parametrize(
        "path", ["en/this/does/not/exist", "en/atlantis", "en/assam/heat-wave/analytics"]
    )
    def test_not_found_page_has_code_message_and_home_button(self, driver, path):
        """404 shows '404', 'Page not found' and a Return Home button, with header and footer"""
        page = NotFoundPage(driver)
        page.open(path)
        assert page.is_not_found_shown(), f"{path}: no 'Page not found' message"
        assert page.code_text() == "404"
        assert driver.find_elements("xpath", "//header") and driver.find_elements("xpath", "//footer")

    def test_return_home_goes_to_the_homepage(self, driver):
        """Return Home leaves the 404 page for the home page"""
        page = NotFoundPage(driver)
        page.open("en/this/does/not/exist")
        assert page.is_not_found_shown()
        page.click_return_home()
        from selenium.webdriver.support.ui import WebDriverWait

        WebDriverWait(driver, 15).until(lambda d: d.current_url.rstrip("/") in (BASE, f"{BASE}/en"))
        assert "Page not found" not in driver.find_element("tag name", "body").text
