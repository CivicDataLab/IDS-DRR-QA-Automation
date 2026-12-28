"""HTTP basic auth for the password-protected preview environment.

Only the frontend host in BASE_URL is protected (the preview API is open), so
credentials are attached to that host only and never leak to other origins.
Active only for TARGET_ENV=preview (HOME_URL_USERNAME/PASSWORD exist as repo secrets and
are exported for every target, so the credential alone must not switch this on).
"""
from urllib.parse import quote, urlsplit

import requests

from config.config import Config

_installed = False


def _host():
    return urlsplit(Config.BASE_URL).netloc.lower()


def enabled():
    return Config.TARGET_ENV == "preview" and bool(Config.USERNAME and Config.BASE_URL)


def install_requests_auth():
    """Make every requests.get/post to the protected host send basic auth (idempotent)."""
    global _installed
    if _installed or not enabled():
        return
    original = requests.sessions.Session.request

    def request(self, method, url, **kwargs):
        if kwargs.get("auth") is None and urlsplit(str(url)).netloc.lower() == _host():
            kwargs["auth"] = (Config.USERNAME, Config.PASSWORD)
        return original(self, method, url, **kwargs)

    requests.sessions.Session.request = request
    _installed = True


def prime_driver(driver):
    """Log a Selenium Chrome session in once; Chrome then reuses the credentials for that origin.

    Primes on /robots.txt, not the home page: the whole site is one basic-auth realm, and
    loading the app here (with its render-blocking third-party scripts) for every new driver
    timed out the renderer under the sharded runs.
    """
    if not enabled():
        return
    parts = urlsplit(Config.BASE_URL)
    driver.get(f"{parts.scheme}://{quote(Config.USERNAME, safe='')}:{quote(Config.PASSWORD, safe='')}@{parts.netloc}/robots.txt")
