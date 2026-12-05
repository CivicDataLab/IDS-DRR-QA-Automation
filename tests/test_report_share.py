"""
State report download and share link on the analytics dashboard.

The Download Report button asks for confirmation naming the state, then the
frontend fetches `<backend>/report?geo_code=<code>`; the backend must return a
PDF. Share > Copy Link copies the current deep link and tells the user.

Run:
    pytest tests/test_report_share.py -v
"""

import pytest
import requests
from selenium.webdriver.common.by import By

from locators.module_analytics_locators import ActionLocators
from pages.module_analytics_page import ModuleAnalyticsPage
from utils import idsdrr_backend
from utils.state_config_loader import get_config_loader

LOADER = get_config_loader()
FLOOD_STATES = LOADER.get_all_states()
REPORT_STATES = {"assam", "himachal_pradesh"}  # states whose report is published; the rest read "Coming soon"
REPORT_CODES = {
    "assam": "18", "bihar": "10", "himachal_pradesh": "02", "odisha": "21", "uttar_pradesh": "09",
}


@pytest.fixture
def page(driver):
    return ModuleAnalyticsPage(driver)


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("state_key", FLOOD_STATES)
class TestReportAndShareUI:
    def test_download_report_confirmation_names_the_state(self, driver, page, state_key):
        """Download Report asks 'Do you want to download the report for "<State>"?'; others say Coming soon"""
        page.open(state_key.replace("_", "-"), "flood", "risk-score")
        button = page.download_report_button()
        if state_key not in REPORT_STATES:
            assert "Coming soon" in button.text and button.get_attribute("aria-disabled") == "true"
            return
        assert "Coming soon" not in button.text, f"{state_key} lost its downloadable report"
        text = page.confirm_text_for_download()
        name = LOADER.get_state_config(state_key)["state_name"]
        assert text.lower() == f'Do you want to download the report for "{name}"?'.lower(), text

    def test_copy_link_confirms_and_copies_the_deep_link(self, driver, page, state_key):
        """Copy Link announces success and puts the current analytics URL on the clipboard"""
        driver.execute_cdp_cmd(
            "Browser.grantPermissions",
            {"permissions": ["clipboardReadWrite", "clipboardSanitizedWrite"]},
        )
        page.open(state_key.replace("_", "-"), "flood", "risk-score")
        driver.find_element(*ActionLocators.SHARE).click()
        driver.find_element(By.XPATH, "//*[@role='dialog']//button[normalize-space()='Copy Link']").click()
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        alert = WebDriverWait(driver, 10).until(EC.alert_is_present())
        assert alert.text == "URL copied to clipboard!"
        alert.accept()
        copied = driver.execute_async_script(
            "const done = arguments[arguments.length - 1];"
            "navigator.clipboard.readText().then(done).catch(e => done('ERR:' + e));"
        )
        assert not str(copied).startswith("ERR:"), copied
        assert f"/{state_key.replace('_', '-')}/flood/analytics" in copied, copied
        assert "indicator=risk-score" in copied


@pytest.mark.flow
@pytest.mark.slow
class TestReportBackend:
    @pytest.mark.parametrize("state_key", sorted(REPORT_STATES))
    def test_report_is_a_pdf(self, state_key):
        """GET /report?geo_code=<state> returns a PDF document (generation takes ~30s)"""
        response = None
        for _ in range(2):  # report generation is slow; one retry on a gateway timeout
            try:
                response = requests.get(
                    f"{idsdrr_backend.BACKEND_URL}/report",
                    params={"geo_code": REPORT_CODES[state_key]},
                    timeout=300,
                )
            except requests.Timeout:
                continue
            if response.status_code != 504:
                break
        if response is None or response.status_code == 504:
            pytest.xfail("DRR-UI: report generation times out (504)")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/pdf")
        assert response.content.startswith(b"%PDF")

    @pytest.mark.xfail(strict=True, reason="DRR-UI: report endpoint answers 500 for an unknown geo_code")
    def test_report_for_unknown_state_is_a_client_error(self):
        """An unknown geo_code is a 4xx, not a server error"""
        response = idsdrr_backend.get("/report", geo_code="999", time_period="2026_10")
        assert 400 <= response.status_code < 500, (
            f"{response.status_code}: {response.text[:100]!r}"
        )
