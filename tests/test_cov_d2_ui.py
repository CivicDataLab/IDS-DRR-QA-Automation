"""
Analytics drill-down and data fidelity on every state x module the target
serves, plus the dataset Metadata panel and the translation language list.

Existing suites check that the table, dropdowns and map render; these pin what
they show against the backend: the state table's risk labels for a chosen
month, the district -> sub-district drill-down (revenue circle, block, tehsil
or sub district, per the state's child_type), a district deep link's detail
pane and chart, and the State picker. State x module comes from utils/cov_data (it
follows EXPECTED_VISIBLE_STATES, so prod only gets its released states).

Run:
    pytest tests/test_cov_d2_ui.py -v
"""

from datetime import datetime
from urllib.parse import urlparse, parse_qs

import pytest
import requests
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.support.ui import WebDriverWait

from config.config import Config
from locators.module_analytics_locators import AnalyticsViewLocators, DetailPaneLocators
from pages.bhashini_page import BhashiniPage
from pages.dataset_page import DatasetInfoPage
from pages.module_analytics_page import ModuleAnalyticsPage
from utils import drr_data as d
from utils.cov_data import KEYS, SM, cases

ROOT = {"flood": "risk-score", "heat": "heat-risk-score"}
RISK = {1: "Very Low Risk", 2: "Low Risk", 3: "Medium Risk", 4: "High Risk", 5: "Very High Risk"}
# Branding turns sub-district drill-down off for heat (withSubDistrictSupport: false).
SUB_DISTRICTS = {"flood": True, "heat": False}
FLOOD = [k for k in KEYS if "flood" in d.MODULES[k]]
# The table filters a picked sub-district on `revenue-circle-code` only; for BLOCK, TEHSIL and
# SUB DISTRICT rows that matches nothing and the table falls back to the whole district.
NARROW_BUG = {"bihar", "himachal_pradesh", "odisha", "uttar_pradesh"}


@pytest.fixture
def page(driver):
    return ModuleAnalyticsPage(driver)


def _period(code, module):
    """The newest month whose root scores differ from the latest (so a page ignoring time-period shows)."""
    periods = d.served_periods(code, module)
    latest = d.served_values(code, module, ROOT[module], periods[0])
    return next((p for p in periods[1:6] if d.served_values(code, module, ROOT[module], p) != latest), periods[0])


def _drill_district(state):
    """(district name, district code, [(child name, child_type)]) for the first district with 2+ children."""
    ct = state["child_type"]
    name, kids = next((n, k) for n, k in sorted(d.served_geo(state["code"], ct).items()) if len(k) > 1)
    return name, kids[0]["district_code"], sorted((k[ct], ct) for k in kids)


def _names(grid):
    return sorted((r[0], r[1]) for r in grid)


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("key,module", cases(SM))
class TestStateTable:
    def test_risk_labels_match_the_backend_for_the_chosen_month(self, page, key, module):
        """State table, deep-linked to a month: one row per district with the backend's composite risk label"""
        s = d.served_state(key)
        period = _period(s["code"], module)
        names = {g["code"]: g["district"] for g in d.served_geo(s["code"], "district")}
        want = sorted(
            (names[c], "DISTRICT", RISK[int(v)])
            for c, v in d.served_values(s["code"], module, ROOT[module], period).items()
        )
        page.open_query(s["slug"], module, f"indicator={ROOT[module]}&view=table&time-period={period}")
        grid = page.poll_table(lambda g: sorted(tuple(r[:3]) for r in g) == want)
        assert page.query().get("time-period") == period
        assert sorted(tuple(r[:3]) for r in grid) == want


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("key,module", cases(SM))
class TestDistrictDrillDown:
    def test_district_table_lists_the_district_and_its_sub_districts(self, page, key, module):
        """A district deep link lists that district plus each of its served sub-districts (heat: the district only)"""
        s = d.served_state(key)
        district, code, kids = _drill_district(s)
        page.open_query(s["slug"], module, f"indicator={ROOT[module]}&view=table&district-code={code}")
        want = sorted([(district, "DISTRICT")] + (kids if SUB_DISTRICTS[module] else []))
        grid = page.poll_table(lambda g: _names(g) == want)
        assert _names(grid) == want

    def test_sub_district_dropdown_offers_exactly_the_districts_children(self, page, key, module):
        """Picking a district fills the second dropdown with that district's sub-districts from the backend"""
        if not SUB_DISTRICTS[module]:
            pytest.skip(f"{module} has no sub-district drill-down")
        s = d.served_state(key)
        district, code, kids = _drill_district(s)
        page.open_query(s["slug"], module, f"indicator={ROOT[module]}&view=table")
        page.district_names()
        page.select_district_by_name(district)
        assert sorted(page.sub_district_names()) == [n for n, _ in kids]
        assert page.query().get("district-code") == code


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("key,module", cases(SM))
def test_map_district_link_opens_its_detail_with_the_backend_risk(page, key, module):
    """A map deep link with district-code opens that district's detail: name, month and the backend's risk level"""
    s = d.served_state(key)
    period = _period(s["code"], module)
    g = sorted(d.served_geo(s["code"], "district"), key=lambda x: x["district"])[0]
    score = d.served_values(s["code"], module, ROOT[module], period)[g["code"]]
    page.open_query(s["slug"], module, f"indicator={ROOT[module]}&view=map&time-period={period}&district-code={g['code']}")
    lines = page.detail_text().split("\n")
    assert f"{g['district'].upper()} DISTRICT" in lines
    assert datetime.strptime(period, "%Y_%m").strftime("%b %Y") in " ".join(lines)
    assert [w for w in DetailPaneLocators.RISK_WORDS if w in lines] == [RISK[int(score)].upper()]


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.xfail(Config.TARGET_ENV == "preview", strict=True, raises=AssertionError,
                   reason="DRR-UI: chart errors 'Failed to generate chart' for the default latest period (preview DataSpace)")
@pytest.mark.parametrize("key", FLOOD)
def test_chart_link_titles_and_draws_the_district(page, key):
    """A chart deep link with district-code titles the chart for that district and draws it"""
    s = d.served_state(key)
    g = sorted(d.served_geo(s["code"], "district"), key=lambda x: x["district"])[0]
    root = next(i["name"] for i in d.served_module_indicators(s["code"], "flood") if i["slug"] == "risk-score")
    title = f"{root} - {g['district']} District"
    page.open_query(s["slug"], "flood", f"indicator=risk-score&view=chart&district-code={g['code']}")
    try:
        WebDriverWait(page.driver, Config.LONG_TIMEOUT + 45).until(
            lambda drv: title in page.main_text() and drv.find_elements(*AnalyticsViewLocators.CHART_CANVAS))
    except TimeoutException:
        pass
    assert title in page.main_text().split("\n")
    assert page.driver.find_elements(*AnalyticsViewLocators.CHART_CANVAS)


@pytest.mark.analytics
@pytest.mark.flow
@pytest.mark.parametrize("key", [
    pytest.param(k, marks=[pytest.mark.xfail(
        strict=True, raises=AssertionError,
        reason="DRR-FE: table sub-district filter matches only revenue-circle-code; block/tehsil/sub-district picks keep the whole district")]
    ) if k in NARROW_BUG else k
    for k in FLOOD
])
def test_choosing_a_sub_district_narrows_the_table_to_it(page, key):
    """Picking a sub-district leaves only that sub-district's row in the table"""
    s = d.served_state(key)
    district, code, kids = _drill_district(s)
    page.open_query(s["slug"], "flood", f"indicator=risk-score&view=table&district-code={code}")
    page.poll_table(lambda g: len(g) == len(kids) + 1)
    page.sub_district_names()
    page.select_sub_district_by_name(kids[0][0])
    grid = page.poll_table(lambda g: _names(g) == [kids[0]], timeout=20)
    assert _names(grid) == [kids[0]]


@pytest.mark.analytics
@pytest.mark.flow
def test_state_picker_moves_the_dashboard_to_the_chosen_state(page):
    """The State picker lists the served flood states; choosing one drops the old district and loads its districts"""
    if len(FLOOD) < 2:
        pytest.skip("only one flood state served")
    start, target = d.served_state(FLOOD[0]), d.served_state(FLOOD[-1])
    page.open_query(start["slug"], "flood", "indicator=risk-score&view=table&district-code="
                    + d.served_geo(start["code"], "district")[0]["code"])
    assert sorted(page.sidebar_state_slugs()) == sorted(k.replace("_", "-") for k in FLOOD)
    page.poll_table(lambda g: len(g) > 0)  # hydrated: a pick before that fires no onChange
    page.select_state(target["name"])
    path = f"/{target['slug']}/flood/analytics"
    try:
        WebDriverWait(page.driver, Config.LONG_TIMEOUT + 30).until(lambda drv: urlparse(drv.current_url).path.endswith(path))
    except TimeoutException:
        pass
    assert urlparse(page.driver.current_url).path.endswith(path)
    want = sorted(g["district"] for g in d.served_geo(target["code"], "district"))
    page.wait_for_map()
    assert not page.query().get("district-code")
    assert sorted(page.district_names()) == want


@pytest.mark.dataset
def test_dataset_metadata_panel_matches_the_dataspace_record(driver):
    """The Metadata panel shows the dataset's DataSpace metadata, formats and category links (source links hidden)"""
    info = DatasetInfoPage(driver)
    driver.get(f"{Config.BASE_URL.rstrip('/')}/en/datasets?size=5&page=1&sort=recent")
    href = info.first_dataset_href()
    driver.get(href)
    text = info.metadata_panel_text()
    api = urlparse(info.download_hrefs()[0])
    record = requests.post(
        f"{api.scheme}://{api.netloc}/api/graphql", timeout=Config.HTTP_TIMEOUT,
        json={"query": "query($f: DatasetFilter){ datasets(filters:$f){ metadata { metadataItem { label } value } categories { name } formats } }",
              "variables": {"f": {"id": urlparse(href).path.rsplit("/", 1)[-1]}}},
    ).json()["data"]["datasets"][0]
    hidden = {"Source Website", "Github Repo Link", "Source"}
    lines = text.split("\n")
    for m in record["metadata"]:
        label, value = m["metadataItem"]["label"], m["value"].strip()
        if label in hidden:
            assert f"{label}:" not in lines, label
        elif value:
            assert value in lines, (label, value)
    assert all(f in lines for f in record["formats"]), record["formats"]
    cats = sorted(parse_qs(urlparse(h).query)["categories"][0] for h in info.metadata_category_hrefs())
    assert cats == sorted(c["name"] for c in record["categories"])


@pytest.mark.component
def test_translation_widget_offers_english_hindi_and_assamese(driver):
    """The Bhashini script is told the page is English and to offer English, Hindi and Assamese"""
    bhashini = BhashiniPage(driver)
    assert bhashini.script_attribute("page-source-language") == "en"
    assert bhashini.script_attribute("translation-language-list") == "en,hi,as"
