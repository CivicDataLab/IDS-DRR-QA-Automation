from selenium.webdriver.common.by import By


class ModuleAnalyticsLocators:
    """Selectors for /<state>/<module>/analytics and the /<state> hub (merged #530, #534)."""

    # Sidebar state picker. A native <select> named "State"; its options are
    # the states the module layout (#530) decided are available for the module.
    STATE_SELECT = (By.CSS_SELECTOR, "select[name='State']")
    STATE_OPTIONS = (By.CSS_SELECTOR, "select[name='State'] option")

    # Indicator heading above the map/chart/table. The class is a CSS-module
    # name (hashed suffix), so match on the stable prefix.
    INDICATOR_TITLE = (By.CSS_SELECTOR, "h2[class*='analyticsIndicatorTitle']")


class StateHubLocators:
    """Selectors for the per-state disaster-type hub (/<state>)."""

    MAIN = (By.TAG_NAME, "main")
    EXPLORE_LINKS = (By.XPATH, "//main//a[normalize-space()='Explore']")


class AnalyticsViewLocators:
    """Selectors for the map / chart / table output of /<state>/<module>/analytics."""

    VIEW_BUTTONS = (
        By.XPATH,
        "//button[normalize-space()='Map View' or normalize-space()='Chart View' or normalize-space()='Table View']",
    )
    SIDEBAR = (By.TAG_NAME, "aside")
    # Sidebar rows are role=button elements carrying the indicator name as aria-label.
    SIDEBAR_LABELLED = (By.CSS_SELECTOR, "aside [aria-label]")

    MAP_DISTRICT_PATHS = (By.CSS_SELECTOR, "path.leaflet-interactive")
    MAP_TOOLTIP = (By.CSS_SELECTOR, ".leaflet-tooltip, [role='tooltip']")
    RESET_ZOOM = (By.XPATH, "//button[normalize-space()='Reset Zoom']")
    CHANGE_LAYER = (By.XPATH, "//button[normalize-space()='Change Layer']")

    TABLE = (By.CSS_SELECTOR, "main table")
    TABLE_HEADERS = (By.CSS_SELECTOR, "main table th")
    TABLE_HEADER_BUTTONS = (By.CSS_SELECTOR, "main table th button")
    TABLE_ROWS = (By.CSS_SELECTOR, "main table tbody tr")
    TABLE_PAGE_INDICATOR = (
        By.XPATH, "//main//*[not(*) and starts-with(normalize-space(),'Page ') and contains(.,' of ')]"
    )
    NEXT_PAGE = (By.XPATH, "//main//button[normalize-space()='Next Page']")
    PREVIOUS_PAGE = (By.XPATH, "//main//button[normalize-space()='Previous Page']")
    FIRST_PAGE = (By.XPATH, "//main//button[normalize-space()='First Page']")
    LAST_PAGE = (By.XPATH, "//main//button[normalize-space()='Last Page']")
    ROWS_PER_PAGE = (By.XPATH, "//main//select[not(@name)]")

    CHART_CANVAS = (By.CSS_SELECTOR, "main canvas")
    CHART_PROMPT = (By.XPATH, "//main//*[starts-with(normalize-space(),'Please select')]")
    CHART_ERROR = (By.XPATH, "//main//*[starts-with(normalize-space(),'Error')]")

    DISTRICT_SELECT = (By.NAME, "district-select")
    DISTRICT_OPTIONS = (By.CSS_SELECTOR, "select[name='district-select'] option")
    SCALE_LINE = (By.CSS_SELECTOR, ".leaflet-control-scale-line")
    ZOOM_IN = (By.CSS_SELECTOR, ".leaflet-control-zoom-in")
    MAP_TOOLTIP_TEXT = (By.CSS_SELECTOR, ".leaflet-popup, .leaflet-tooltip")
    MONTH_PICKER = (By.XPATH, "//button[@aria-label='Calendar']")


class DetailPaneLocators:
    """The output/detail pane (desktop) shown after a district is clicked."""

    CLOSE = (By.CSS_SELECTOR, "[aria-label='Close details']")
    PANE = (By.XPATH, "//*[@aria-label='Close details']/ancestor::*[self::div or self::section or self::aside][3]")
    CONTRIBUTING = (By.XPATH, "//*[contains(normalize-space(text()),'indicators contributing to')]")
    DOC_LINK = (By.XPATH, "//main//a[normalize-space()='Read the Documentation']")
    SOURCE_LINK = (By.XPATH, "//main//a[normalize-space()='Explore Source Data']")
    RISK_WORDS = ("VERY LOW RISK", "LOW RISK", "MEDIUM RISK", "HIGH RISK", "VERY HIGH RISK")
    ABOUT_CALCULATION = (By.XPATH, "//main//*[contains(normalize-space(text()),'is calculated using')]")


class ActionLocators:
    """Sidebar actions."""

    DOWNLOAD_REPORT = (By.XPATH, "//button[starts-with(normalize-space(),'Download Report')]")
    SHARE = (By.XPATH, "//button[normalize-space()='Share']")


class NotFoundLocators:
    HEADING_404 = (By.XPATH, "//*[normalize-space()='404']")
    MESSAGE = (By.XPATH, "//*[normalize-space()='Page not found']")
    HOME_BUTTON = (By.XPATH, "//*[self::a or self::button][normalize-space()='Return Home']")


class HubLocators:
    HEADING = (By.XPATH, "//main//*[contains(normalize-space(text()),'Analytics Dashboards')]")
    CARD_TAGS = (By.XPATH, "//main//*[contains(normalize-space(text()),'Insights across') or contains(normalize-space(text()),'Very High Risk regions')]")
    NOTE = (By.CSS_SELECTOR, "main [role='note']")


class MobileAnalyticsLocators:
    """Bottom bar and drawers of analytics-mobile-layout (<1023px)."""

    BAR_MAP = (By.XPATH, "//button[normalize-space()='Map']")
    BAR_CHART = (By.XPATH, "//button[normalize-space()='Chart']")
    BAR_TABLE = (By.XPATH, "//button[normalize-space()='Table']")
    BAR_MORE = (By.XPATH, "//button[normalize-space()='More']")
    FILTER_BUTTON = (By.CSS_SELECTOR, "button[aria-label='Filter']")
    DIALOG = (By.CSS_SELECTOR, "[role='dialog']")
    DIALOG_ACTIONS = (By.XPATH, "//*[@role='dialog']//button[normalize-space()='Share' or starts-with(normalize-space(),'Download Report')]")


class SitePageLocators:
    """Home sections and static pages."""

    HOME_SECTIONS = (By.CSS_SELECTOR, "main section")
    HEADINGS = (By.CSS_SELECTOR, "main h1, main h2, main h3")
    PRIVACY_HEADINGS = (By.CSS_SELECTOR, "main h1, main h2")


class DrillDownLocators:
    """Sub-district dropdown (revenue circle / block / tehsil / sub district, per state child_type)."""

    SUB_DISTRICT_SELECT = (By.NAME, "revenue-circle-select")
    SUB_DISTRICT_OPTIONS = (By.CSS_SELECTOR, "select[name='revenue-circle-select'] option")
