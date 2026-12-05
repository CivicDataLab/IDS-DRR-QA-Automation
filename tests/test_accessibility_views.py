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
from tests.test_accessibility import _scan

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
PARAMS = [
    pytest.param(
        name,
        marks=pytest.mark.xfail(strict=True, reason=f"DRR-UI: axe {KNOWN[name]}") if name in KNOWN else (),
    )
    for name in PAGES
]


@pytest.mark.accessibility
@pytest.mark.parametrize("name", PARAMS)
def test_view_has_no_critical_or_serious_axe_violations(driver, name):
    """The view has no critical/serious axe-core violations"""
    critical = _scan(driver, f"{BASE}/{PAGES[name]}")
    assert not critical, f"{name}: {[(v['id'], len(v['nodes'])) for v in critical]}"
