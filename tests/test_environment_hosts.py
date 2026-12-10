"""Public-environment plumbing: TLS, old-host redirects, preview auth, indexing rules.

Run per target (TARGET_ENV): prod -> drr.civicdataspace.in, preview -> preview.drr.civicdataspace.in.
"""
import re
import socket
import ssl
import time
from urllib.parse import urlsplit

import pytest
import requests

from config.config import Config

PROD_HOST = "drr.civicdataspace.in"
OLD_FRONTENDS = ["drr.open-contracting.in", "drr-dev.open-contracting.in"]
OLD_APIS = ["drr.backend.open-contracting.in", "hp.drr.backend.open-contracting.in"]
BASE = Config.BASE_URL.rstrip("/")
HOST = urlsplit(BASE).netloc
GRAPHQL = Config.IDS_DRR_BACKEND_GRAPHQL_URL
API = urlsplit(GRAPHQL).netloc

prod_only = pytest.mark.skipif(Config.TARGET_ENV != "prod", reason="prod target only")
preview_only = pytest.mark.skipif(Config.TARGET_ENV != "preview", reason="preview target only")
pytestmark = pytest.mark.environment


def _cert_days_left(host):
    with socket.create_connection((host, 443), timeout=15) as sock:
        with ssl.create_default_context().wrap_socket(sock, server_hostname=host) as tls:  # raises if name/chain wrong
            expires = ssl.cert_time_to_seconds(tls.getpeercert()["notAfter"])
    return (expires - time.time()) / 86400


@pytest.mark.smoke
@pytest.mark.parametrize("host", sorted({h for h in (HOST, API) if h}))
def test_certificate_valid_and_not_expiring(host):
    assert _cert_days_left(host) > 14, f"{host}: certificate expires in under 14 days"


@pytest.mark.smoke
@preview_only
def test_preview_requires_login():
    r = _anonymous_get(BASE + "/en")
    assert r.status_code == 401, "preview must not be viewable without the password"
    assert "basic" in r.headers.get("WWW-Authenticate", "").lower()


def _anonymous_get(url, **kw):
    """GET without the credentials the suite attaches automatically to the protected host."""
    return requests.get(url, timeout=Config.HTTP_TIMEOUT, auth=("", ""), headers={"Authorization": ""}, **kw)


@pytest.mark.smoke
@preview_only
def test_preview_serves_with_login():
    assert requests.get(BASE + "/en", timeout=Config.HTTP_TIMEOUT).status_code == 200


@preview_only
def test_preview_is_not_indexable():
    r = requests.get(BASE + "/en", timeout=Config.HTTP_TIMEOUT)
    assert "noindex" in r.headers.get("X-Robots-Tag", "").lower()


@preview_only
def test_preview_api_stays_open_for_the_browser():
    r = requests.post(GRAPHQL, json={"query": "{ getStates { slug } }"}, timeout=Config.HTTP_TIMEOUT)
    assert r.status_code == 200 and r.json()["data"]["getStates"]


@pytest.mark.smoke
@prod_only
@pytest.mark.parametrize("old", OLD_FRONTENDS)
def test_old_frontend_hosts_redirect_to_prod(old):
    r = requests.get(f"https://{old}/en/assam?x=1", timeout=Config.HTTP_TIMEOUT, allow_redirects=False)
    # 302 while the move is being verified; switch to 301 together with the nginx change.
    assert r.status_code in (301, 302)
    assert r.headers["Location"] == f"https://{PROD_HOST}/en/assam?x=1", "path and query must survive the redirect"


@prod_only
@pytest.mark.parametrize("old", OLD_APIS)
def test_old_api_hosts_still_answer_posts(old):
    """A 301 would turn the POST into a GET and break CORS preflights from cached bundles."""
    r = requests.post(f"https://{old}/graphql", json={"query": "{ getStates { slug } }"}, timeout=Config.HTTP_TIMEOUT, allow_redirects=False)
    assert r.status_code == 200


@prod_only
def test_prod_is_indexable_and_names_itself():
    robots = requests.get(BASE + "/robots.txt", timeout=Config.HTTP_TIMEOUT)
    assert robots.status_code == 200 and "disallow: /\n" not in robots.text.lower() + "\n"
    assert f"https://{PROD_HOST}/sitemap.xml" in robots.text


@pytest.mark.parametrize("path", ["/en", "/sitemap.xml"])
def test_served_pages_do_not_name_old_hosts(path):
    body = requests.get(BASE + path, timeout=Config.HTTP_TIMEOUT).text
    found = sorted(set(re.findall(r"[\w.-]*open-contracting\.in", body)) & set(OLD_FRONTENDS + OLD_APIS))
    assert not found, f"{path} still references old hosts: {found}"


@prod_only
def test_odisha_is_coming_soon_not_live():
    home = requests.get(BASE + "/en", timeout=Config.HTTP_TIMEOUT).text.lower()
    assert "odisha" in home and "coming soon" in home
    assert requests.get(f"{BASE}/en/odisha/flood/analytics", timeout=Config.HTTP_TIMEOUT).status_code == 404
