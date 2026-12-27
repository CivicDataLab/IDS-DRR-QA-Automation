from urllib.parse import parse_qs, urlparse

from selenium.common.exceptions import TimeoutException
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from config.config import Config
from locators.module_analytics_locators import (
    ActionLocators,
    AnalyticsViewLocators,
    DetailPaneLocators,
    DrillDownLocators,
    HubLocators,
    MobileAnalyticsLocators,
    ModuleAnalyticsLocators,
    NotFoundLocators,
    SitePageLocators,
    StateHubLocators,
)
from pages.base_page import BasePage


def _site_url(path):
    return f"{Config.BASE_URL.rstrip('/')}/{path.lstrip('/')}"


class ModuleAnalyticsPage(BasePage):
    """Page Object for /<state>/<module>/analytics (module-aware analytics dashboard)."""

    def open(self, state_slug, module_slug, indicator, view="map"):
        """Load a module dashboard and wait until its indicator heading has rendered."""
        self._expanded = set()
        self.driver.get(
            _site_url(f"{state_slug}/{module_slug}/analytics?indicator={indicator}&view={view}")
        )
        WebDriverWait(self.driver, Config.LONG_TIMEOUT).until(
            EC.visibility_of_element_located(ModuleAnalyticsLocators.INDICATOR_TITLE)
        )

    def sidebar_state_slugs(self):
        """Slugs of the states offered in the sidebar State picker, in order."""
        WebDriverWait(self.driver, Config.LONG_TIMEOUT).until(
            EC.presence_of_element_located(ModuleAnalyticsLocators.STATE_SELECT)
        )
        return [
            option.get_attribute("value")
            for option in self.driver.find_elements(*ModuleAnalyticsLocators.STATE_OPTIONS)
        ]

    def indicator_heading(self):
        """(visible text, title attribute) of the indicator heading."""
        heading = self.driver.find_element(*ModuleAnalyticsLocators.INDICATOR_TITLE)
        return heading.text.strip(), heading.get_attribute("title")

    SECTIONS = ("Hazard", "Exposure", "Vulnerability", "Government Response")

    def open_query(self, state_slug, module_slug, query, wait_heading=True):
        """Load /<state>/<module>/analytics?<query> verbatim (deep links, bad params)."""
        self._expanded = set()
        self.driver.get(_site_url(f"en/{state_slug}/{module_slug}/analytics?{query}"))
        if wait_heading:
            WebDriverWait(self.driver, Config.LONG_TIMEOUT).until(
                EC.visibility_of_element_located(ModuleAnalyticsLocators.INDICATOR_TITLE)
            )

    def query(self):
        """Current URL query as {name: first value}."""
        return {k: v[0] for k, v in parse_qs(urlparse(self.driver.current_url).query).items()}

    def wait_for_query(self, name, timeout=None):
        """Wait until the URL carries `name` (the app adds time-period after hydration)."""
        WebDriverWait(self.driver, timeout or Config.LONG_TIMEOUT).until(lambda d: name in self.query())
        return self.query()[name]

    def offered_views(self):
        """Visible view-toggle labels, e.g. ['Map View', 'Table View']."""
        return [b.text.strip() for b in self.driver.find_elements(*AnalyticsViewLocators.VIEW_BUTTONS)]

    def expand_sections(self):
        """Open every sidebar section once (a second click would collapse it again)."""
        self._expanded = getattr(self, "_expanded", set())
        for section in self.SECTIONS:
            if section in self._expanded:
                continue
            before = len(self.driver.find_elements(*AnalyticsViewLocators.SIDEBAR_LABELLED))
            el = WebDriverWait(self.driver, Config.DEFAULT_TIMEOUT).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, f"aside [aria-label='{section}']"))
            )
            el.click()
            self._expanded.add(section)
            try:
                WebDriverWait(self.driver, 3).until(
                    lambda d: len(d.find_elements(*AnalyticsViewLocators.SIDEBAR_LABELLED)) > before
                )
            except TimeoutException:
                pass  # a section with no indicators

    def sidebar_indicators(self):
        """{section: [indicator names]} as served, plus 'root' for the composite indicator."""
        self.expand_sections()
        labels = [
            e.get_attribute("aria-label")
            for e in self.driver.find_elements(*AnalyticsViewLocators.SIDEBAR_LABELLED)
        ]
        result, current = {"root": labels[0]}, None
        for label in labels[1:]:
            if label == "Close details":
                continue
            if label in self.SECTIONS:
                current = label
                result[current] = []
            elif current:
                result[current].append(label)
        return result

    @staticmethod
    def _literal(text):
        if "'" not in text:
            return f"'{text}'"
        return "concat(" + ", \"'\", ".join(f"'{part}'" for part in text.split("'")) + ")"

    def select_indicator(self, name):
        """Click a sidebar indicator by its aria-label and wait for the URL indicator to change."""
        self.expand_sections()
        previous = self.query().get("indicator")
        el = WebDriverWait(self.driver, Config.DEFAULT_TIMEOUT).until(
            EC.presence_of_element_located((By.XPATH, f"//aside//*[@aria-label={self._literal(name)}]"))
        )
        self.driver.execute_script("arguments[0].scrollIntoView({block: 'center'})", el)
        el.click()
        WebDriverWait(self.driver, Config.DEFAULT_TIMEOUT).until(lambda d: self.query().get("indicator") != previous)

    def wait_for_heading(self, name):
        """Wait for the indicator heading to read `name` (map/chart views; table keeps the root title)."""
        WebDriverWait(self.driver, Config.DEFAULT_TIMEOUT).until(lambda d: self.indicator_heading()[0] == name)

    def district_paths(self):
        return self.driver.find_elements(*AnalyticsViewLocators.MAP_DISTRICT_PATHS)

    def wait_for_map(self):
        WebDriverWait(self.driver, Config.LONG_TIMEOUT + 10).until(lambda d: len(self.district_paths()) > 0)
        return len(self.district_paths())

    def click_district(self, index=3):
        """Click the index-th district polygon (JS dispatch: Leaflet paths are not always hit-testable)."""
        WebDriverWait(self.driver, Config.LONG_TIMEOUT).until(lambda d: len(self.district_paths()) > index)
        path = self.district_paths()[index]
        self.driver.execute_script(
            "arguments[0].dispatchEvent(new MouseEvent('click', {bubbles: true}))", path
        )

    def open_district_detail(self, index=3, attempts=4):
        """Click a district until its detail card appears (the map re-renders after an indicator change)."""
        for _ in range(attempts):
            self.click_district(index)
            try:
                WebDriverWait(self.driver, 3).until(lambda d: " DISTRICT" in self.main_text())
                return
            except TimeoutException:
                continue
        raise AssertionError("district detail never opened after clicking the map")

    def district_names(self):
        """District names offered by the dropdown (placeholder excluded), once it has loaded."""
        WebDriverWait(self.driver, Config.LONG_TIMEOUT + 10).until(
            lambda d: any(o.get_attribute("value") for o in d.find_elements(*AnalyticsViewLocators.DISTRICT_OPTIONS))
        )
        return [
            o.text.strip()
            for o in self.driver.find_elements(*AnalyticsViewLocators.DISTRICT_OPTIONS)
            if o.get_attribute("value")
        ]

    def hover_district(self, index=4):
        """Fire Leaflet's mouseover on a polygon and return the tooltip text."""
        WebDriverWait(self.driver, Config.LONG_TIMEOUT).until(lambda d: len(self.district_paths()) > index)
        for _ in range(4):
            self.driver.execute_script(
                "arguments[0].dispatchEvent(new MouseEvent('mouseover', {bubbles: true}))",
                self.district_paths()[index],
            )
            try:
                return WebDriverWait(self.driver, 3).until(
                    lambda d: next(
                        (e.text for e in d.find_elements(*AnalyticsViewLocators.MAP_TOOLTIP_TEXT) if e.text.strip()),
                        None,
                    )
                )
            except TimeoutException:
                continue  # Leaflet binds its handlers a moment after the polygons appear
        raise AssertionError("hovering a district showed no tooltip")

    def state_extent(self):
        """Width of all district polygons as a fraction of the map container (0..n)."""
        return self.driver.execute_script(
            "const ps=[...document.querySelectorAll('path.leaflet-interactive')];"
            "let l=1e9,r=-1e9;"
            "ps.forEach(p=>{const q=p.getBoundingClientRect();l=Math.min(l,q.left);r=Math.max(r,q.right)});"
            "return (r-l)/document.querySelector('.leaflet-container').getBoundingClientRect().width"
        )

    def settled_extent(self, wait=2.0):
        """state_extent() once the fit-to-bounds animation has stopped changing it."""
        import time

        last = None
        for _ in range(10):
            current = round(self.state_extent(), 2)
            if current == last:
                return current
            last = current
            time.sleep(wait / 4)
        return last

    def body_text(self):
        return self.driver.find_element(By.TAG_NAME, "body").text

    def main_text(self):
        return self.driver.find_element(By.TAG_NAME, "main").text

    def detail_text(self):
        """Visible text of the page once a district detail is open."""
        WebDriverWait(self.driver, Config.DEFAULT_TIMEOUT).until(
            lambda d: "DISTRICT" in self.main_text() and "contributing to" in self.main_text()
        )
        return self.main_text()

    def wait_for_table(self):
        WebDriverWait(self.driver, Config.LONG_TIMEOUT).until(
            lambda d: self.driver.find_elements(*AnalyticsViewLocators.TABLE_ROWS)
            or "No data available" in self.main_text()
        )

    def table_headers(self):
        return [h.text.strip() for h in self.driver.find_elements(*AnalyticsViewLocators.TABLE_HEADERS)]

    def wait_for_table_column(self, name, timeout=None):
        """Wait until the table has a column titled `name`; returns the headers seen last."""
        try:
            WebDriverWait(self.driver, timeout or Config.DEFAULT_TIMEOUT).until(
                lambda d: name in self.table_headers() and self.table_rows()
            )
        except TimeoutException:
            pass
        return self.table_headers()

    def table_rows(self):
        return self.driver.find_elements(*AnalyticsViewLocators.TABLE_ROWS)

    def table_column(self, index):
        return [
            row.find_elements(By.TAG_NAME, "td")[index].text
            for row in self.table_rows()
        ]

    def page_indicator(self):
        return self.driver.find_element(*AnalyticsViewLocators.TABLE_PAGE_INDICATOR).text.strip()

    def click_pager(self, locator):
        el = self.driver.find_element(*locator)
        self.driver.execute_script("arguments[0].click()", el)

    def rows_per_page(self, count):
        Select(self.driver.find_element(*AnalyticsViewLocators.ROWS_PER_PAGE)).select_by_visible_text(str(count))

    def select_district_by_name(self, name):
        Select(self.driver.find_element(*AnalyticsViewLocators.DISTRICT_SELECT)).select_by_visible_text(name)

    def confirm_text_for_download(self):
        """Click Download Report and return (alert text), dismissing the confirm."""
        el = WebDriverWait(self.driver, Config.DEFAULT_TIMEOUT).until(
            EC.presence_of_element_located(ActionLocators.DOWNLOAD_REPORT)
        )
        self.driver.execute_script("arguments[0].click()", el)
        alert = WebDriverWait(self.driver, Config.DEFAULT_TIMEOUT).until(EC.alert_is_present())
        text = alert.text
        alert.dismiss()
        return text

    def download_report_button(self):
        return self.driver.find_element(*ActionLocators.DOWNLOAD_REPORT)

    def has_dialog(self):
        return bool(self.driver.find_elements(*MobileAnalyticsLocators.DIALOG))

    def table_grid(self):
        """Every body row of the analytics table as a list of cell texts (one script call)."""
        return self.driver.execute_script(
            "return [...document.querySelectorAll('main table tbody tr')]"
            ".map(r => [...r.cells].map(c => c.innerText.replace(/\\s+/g, ' ').trim()))"
        )

    def poll_table(self, done, timeout=45):
        """Re-read the table (100 rows a page) until done(grid) holds; returns the last grid seen.

        The table remounts on every data change and drops back to 10 rows, so the page size
        is set again inside the loop. Callers assert on the result, so a mismatch fails there.
        """
        import time

        grid, end = [], time.time() + timeout
        while time.time() < end:
            try:
                select = Select(self.driver.find_element(*AnalyticsViewLocators.ROWS_PER_PAGE))
                if select.first_selected_option.text.strip() != "100":
                    select.select_by_visible_text("100")
                grid = self.table_grid()
                if done(grid):
                    return grid
            except Exception:
                pass  # mid-remount: stale select or rows
            time.sleep(1)
        return grid

    def sub_district_names(self, timeout=None):
        """Options of the sub-district dropdown (placeholder excluded), once it has filled."""
        def names(d):
            return [o.text.strip() for o in d.find_elements(*DrillDownLocators.SUB_DISTRICT_OPTIONS) if o.get_attribute("value")]
        try:
            WebDriverWait(self.driver, timeout or Config.LONG_TIMEOUT).until(names)
        except TimeoutException:
            pass
        return names(self.driver)

    def select_sub_district_by_name(self, name):
        Select(self.driver.find_element(*DrillDownLocators.SUB_DISTRICT_SELECT)).select_by_visible_text(name)

    def select_state(self, name):
        """Pick a state in the sidebar State picker by its visible name."""
        Select(self.driver.find_element(*ModuleAnalyticsLocators.STATE_SELECT)).select_by_visible_text(name)


class StateHubPage(BasePage):
    """Page Object for the per-state hub (/<state>) listing that state's disaster modules."""

    def open(self, state_slug):
        """Load the hub and wait for its module cards (Explore links) to render."""
        self.driver.get(_site_url(state_slug))
        WebDriverWait(self.driver, Config.LONG_TIMEOUT).until(
            EC.visibility_of_element_located(StateHubLocators.EXPLORE_LINKS)
        )

    def main_text(self):
        """Visible text of the page body (the hub's cards and notes)."""
        return self.driver.find_element(*StateHubLocators.MAIN).text


def fetch_text(path, **kwargs):
    """GET a site path with requests (no browser); returns the Response."""
    import requests

    return requests.get(_site_url(path), timeout=Config.HTTP_TIMEOUT, **kwargs)


class NotFoundPage(BasePage):
    """The 404 page (app/[locale]/not-found.tsx)."""

    def open(self, path):
        self.driver.get(_site_url(path))

    def is_not_found_shown(self):
        try:
            WebDriverWait(self.driver, Config.DEFAULT_TIMEOUT).until(
                EC.visibility_of_element_located(NotFoundLocators.MESSAGE)
            )
            return True
        except TimeoutException:
            return False

    def code_text(self):
        return self.driver.find_element(*NotFoundLocators.HEADING_404).text

    def click_return_home(self):
        self.driver.find_element(*NotFoundLocators.HOME_BUTTON).click()


class HubPage(StateHubPage):
    """State hub helpers beyond StateHubPage (cards, stats, links)."""

    def explore_hrefs(self):
        return [
            a.get_attribute("href")
            for a in self.driver.find_elements(*StateHubLocators.EXPLORE_LINKS)
        ]

    def heading(self):
        return self.driver.find_element(*HubLocators.HEADING).text.strip()

    def card_titles(self):
        """Module names shown as card titles (first line of each card containing Explore)."""
        cards = self.driver.find_elements(
            By.XPATH, "//main//a[normalize-space()='Explore']/ancestor::div[contains(@class,'flex-col')][1]"
        )
        return [c.text.split("\n")[0].strip() for c in cards]

    def stat_tags(self):
        return [e.text.strip() for e in self.driver.find_elements(*HubLocators.CARD_TAGS)]
