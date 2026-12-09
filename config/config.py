import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    """
    Central configuration for the test framework.
    All values are loaded from .env file.
    """

    # Environment
    IS_LOCAL = os.getenv('LOCAL', 'true').lower() == 'true'
    REMOTE_LINK = os.getenv('REMOTE_LINK', '')

    # URLs
    # Support both production and development URLs
    # TEST_URL (picked per target by the workflow) wins; then DEV_URL, then URL.
    # Before 2026-12 the workflow computed TEST_URL but nothing read it, so every
    # target (prod included) ran against the DEV_URL secret.
    BASE_URL = os.getenv('TEST_URL') or os.getenv('DEV_URL') or os.getenv('URL', '')
    HOME_URL_4 = os.getenv('HOME_URL_4', '')
    MEDIUM_URL = os.getenv('MEDIUM_URL', '')

    # Target environment name (dev | preview | prod); the workflow exports it.
    TARGET_ENV = os.getenv('TARGET_ENV', 'dev').lower()

    # Environment indicator
    ENVIRONMENT = 'development' if os.getenv('DEV_URL') else 'production'

    # DataSpace instances backing IDS-DRR.
    # These host the datasets IDS-DRR reads from; an outage here silently breaks
    # the platform, so availability is smoke-checked directly.
    DATASPACE_DEV_URL = os.getenv(
        'DATASPACE_DEV_URL', 'https://dev.dataspace.open-contracting.in'
    )
    DATASPACE_PROD_URL = os.getenv(
        'DATASPACE_PROD_URL', 'https://dataspace.open-contracting.in'
    )

    # The DataSpace GraphQL APIs. These fail independently of the web UIs above —
    # on 2026-09-03 the API container and the frontend process went down for two
    # different reasons, so probing only the UI can miss a dead API entirely.
    DATASPACE_DEV_API_URL = os.getenv(
        'DATASPACE_DEV_API_URL', 'https://api.dev.dataspace.open-contracting.in/api/graphql'
    )
    DATASPACE_PROD_API_URL = os.getenv(
        'DATASPACE_PROD_API_URL', 'https://api.dataspace.open-contracting.in/api/graphql'
    )

    # The IDS-DRR Data Management (backend) GraphQL API itself — not DataSpace.
    # This is what NEXT_PUBLIC_DATA_MANAGEMENT_LAYER_URL points the frontend at;
    # its getStates query exposes each state's resource_id and modules list.
    IDS_DRR_BACKEND_GRAPHQL_URL = os.getenv(
        'IDS_DRR_BACKEND_GRAPHQL_URL', 'https://hp.drr.backend.open-contracting.in/graphql'
    )

    # States the target environment advertises (comma-separated, e.g. "assam").
    # Empty = every state is expected (dev). Prod sets this because unreleased
    # states are hidden there; state-parametrized tests follow it.
    EXPECTED_VISIBLE_STATES = [
        n.strip().lower().replace("-", " ").replace("_", " ")
        for n in os.getenv('EXPECTED_VISIBLE_STATES', '').split(',') if n.strip()
    ]

    @classmethod
    def state_is_visible(cls, name):
        """True if `name` (display name, slug or key) should be advertised on the target env."""
        if not cls.EXPECTED_VISIBLE_STATES:
            return True
        return name.strip().lower().replace("-", " ").replace("_", " ") in cls.EXPECTED_VISIBLE_STATES

    # Timeout (seconds) for plain HTTP availability probes
    HTTP_TIMEOUT = int(os.getenv('HTTP_TIMEOUT', '20'))

    # Authentication
    USERNAME = os.getenv('HOME_URL_USERNAME', '')
    PASSWORD = os.getenv('HOME_URL_PASSWORD', '')

    # Timeouts (in seconds) - OPTIMIZED defaults for better performance
    DEFAULT_TIMEOUT = int(os.getenv('DEFAULT_TIMEOUT', '10'))  # Reduced from 20
    SHORT_TIMEOUT = int(os.getenv('SHORT_TIMEOUT', '5'))       # Reduced from 10
    LONG_TIMEOUT = int(os.getenv('LONG_TIMEOUT', '15'))        # Reduced from 30
    PAGE_LOAD_TIMEOUT = int(os.getenv('PAGE_LOAD_TIMEOUT', '30'))
    IMPLICIT_WAIT = int(os.getenv('IMPLICIT_WAIT', '1'))

    # Browser Settings - can be customized in .env or use defaults
    WINDOW_WIDTH = int(os.getenv('WINDOW_WIDTH', '1920'))
    WINDOW_HEIGHT = int(os.getenv('WINDOW_HEIGHT', '1080'))
    HEADLESS = os.getenv('HEADLESS', 'false').lower() == 'true'

    # Directory paths (constants, not in .env)
    SCREENSHOTS_DIR = './screenshots'
    ANALYTICS_SCREENSHOTS_DIR = './screenshots/analytics'
    DATASETS_SCREENSHOTS_DIR = './screenshots/datasets'
    REPORT_DIR = './reports'
    REPORT_FILENAME = 'comprehensive_report.pdf'
