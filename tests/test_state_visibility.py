"""
IDS-DRR - hidden states stay hidden.

A deployment can advertise only some states (prod: VISIBLE_STATES in the
backend's .env; the rest are imported but hidden). These read-only probes pin
that contract against the target environment:

  * getStates returns exactly the expected visible states (when
    EXPECTED_VISIBLE_STATES is set; on dev it is unset and every state shows);
  * a hidden state's dashboard (/en/<slug>/flood/analytics) 404s on the frontend. The
    shorter /en/<slug>/analytics redirects to the state hub, which still renders a
    heading for any state in the branding config, so it is not the signal.

Set EXPECTED_VISIBLE_STATES=assam (what _test.yml does for prod) and run:
    pytest tests/test_state_visibility.py -v
"""

import pytest
import requests

from config.config import Config
from utils.idsdrr_backend import GRAPHQL_URL

# Every state the suite knows about (config/states/states_master.yaml).
KNOWN_SLUGS = ["assam", "bihar", "himachal-pradesh", "odisha", "uttar-pradesh"]

needs_expected = pytest.mark.skipif(
    not Config.EXPECTED_VISIBLE_STATES, reason="EXPECTED_VISIBLE_STATES not set (every state is visible)"
)
HIDDEN = [s for s in KNOWN_SLUGS if not Config.state_is_visible(s)]


@pytest.mark.smoke
@needs_expected
def test_get_states_lists_exactly_the_visible_states():
    # Only `slug`: older backends (prod before the first CD deploy) have no `modules` field.
    response = requests.post(GRAPHQL_URL, json={"query": "{ getStates { slug } }"}, timeout=Config.HTTP_TIMEOUT)
    advertised = {s["slug"].replace("-", " ") for s in response.json()["data"]["getStates"]}
    assert advertised == set(Config.EXPECTED_VISIBLE_STATES), (
        f"getStates advertises {sorted(advertised)}, expected {sorted(Config.EXPECTED_VISIBLE_STATES)}"
    )


@pytest.mark.smoke
@needs_expected
@pytest.mark.parametrize("slug", HIDDEN or ["none"])
def test_hidden_state_route_is_not_found(slug):
    if slug == "none":
        pytest.skip("no hidden states for this environment")
    url = f"{Config.BASE_URL.rstrip('/')}/en/{slug}/flood/analytics"
    status = requests.get(url, timeout=Config.HTTP_TIMEOUT, allow_redirects=True).status_code
    assert status == 404, f"hidden state {slug} is reachable: {url} returned HTTP {status}"
