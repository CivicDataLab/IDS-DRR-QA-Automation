"""
axe-core scans of views the base accessibility suite does not reach: the
analytics chart and table views (flood and heat), the state hub, privacy
policy, 404 page and a dataset detail page.

Same rule as test_accessibility.py: only critical/serious violations fail.

Run:
    pytest tests/test_accessibility_views.py -v
"""

import pytest

from config.config import Config
from axe_selenium_python import Axe
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait

from tests.test_accessibility import CRITICAL_IMPACTS, _scan, _wait_for_dom_to_settle

# Scan the page users get, Bhashini widget included (see DriverFactory).
pytestmark = pytest.mark.bhashini

BASE = Config.BASE_URL.rstrip("/")
DATASET_ID = "3e760ed0-93c2-4010-aadf-f8f1383a41d3"

PAGES = {
    "hub": "en/assam",
    "flood_chart": "en/assam/flood/analytics?indicator=risk-score&view=chart",
    "flood_table": "en/assam/flood/analytics?indicator=risk-score&view=table",
    "heat_table": "en/assam/heat/analytics?indicator=heat-risk-score&view=table",
    "heat_map": "en/assam/heat/analytics?indicator=heat-risk-score&view=map",
    "privacy": "en/privacy-policy",
    "not_found": "en/this/does/not/exist",
    "dataset_detail": f"en/datasets/{DATASET_ID}",
}

# Violations seen live 2026-12-05 (critical/serious only).
KNOWN = {
    "hub": "color-contrast on the state hub",
    "flood_chart": "aria-allowed-attr, label, nested-interactive, select-name on the chart view",
    "flood_table": "nested-interactive, select-name on the table view",
    "heat_table": "nested-interactive, select-name on the heat table view",
    "heat_map": "nested-interactive, select-name on the heat map view",
    "privacy": "color-contrast on the privacy policy",
    "not_found": "color-contrast on the 404 page",
}
# Reproduced with axe-core 3.1.1 (axe-selenium-python 2.1.6, as CI installs): aria-required-children on
# button.bhashini-dropdown-btn (role=combobox, aria-haspopup=listbox, no listbox child) - the Bhashini
# language widget. axe 4.x (axe-selenium-python 3.x) does not flag it, so this xfail is CI-axe specific.

PARAMS = [
    pytest.param(
        name,
        marks=(
            pytest.mark.xfail(
                strict=True,
                reason="DRR-UI: dataset detail page violates aria-required-children (axe)",
            )
            if name == "dataset_detail"
            else pytest.mark.xfail(strict=True, reason=f"DRR-UI: axe {KNOWN[name]}") if name in KNOWN else ()
        ),
    )
    for name in PAGES
]


def _scan_when_loaded(driver, url, marker):
    """Like _scan, but only once `marker` is in <main>: the dataset body streams in after the
    header, and CI once scanned the half-rendered page (aria-required-children, 1 node)."""
    driver.get(url)
    WebDriverWait(driver, 60).until(lambda d: marker in d.find_element(By.TAG_NAME, "main").text)
    _wait_for_dom_to_settle(driver)
    axe = Axe(driver)
    axe.inject()
    return [v for v in axe.run()["violations"] if v["impact"] in CRITICAL_IMPACTS]


@pytest.mark.accessibility
@pytest.mark.parametrize("name", PARAMS)
def test_view_has_no_critical_or_serious_axe_violations(driver, name):
    """The view has no critical/serious axe-core violations"""
    if name == "dataset_detail":
        critical = _scan_when_loaded(driver, f"{BASE}/{PAGES[name]}", "Downloadable Resources")
    else:
        critical = _scan(driver, f"{BASE}/{PAGES[name]}")
    assert not critical, f"{name}: {[(v['id'], len(v['nodes'])) for v in critical]}"
