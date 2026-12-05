"""
Plain-HTTP helpers for the IDS-DRR Data Management backend (not DataSpace).

The same env var / default is used by the other in-flight backend probes
(IDS_DRR_BACKEND_GRAPHQL_URL), so a single override points every test at the
same deployment. Read-only: GraphQL queries and GET requests only.
"""

import os

import pytest
import requests

from config.config import Config

GRAPHQL_URL = os.getenv(
    "IDS_DRR_BACKEND_GRAPHQL_URL", "https://hp.drr.backend.open-contracting.in/graphql"
)
# REST routes (raster/...) live on the same host as /graphql.
BACKEND_URL = GRAPHQL_URL.rsplit("/graphql", 1)[0]

_HEADERS = {"User-Agent": "IDS-DRR-QA-Automation/read-only-probe"}


def get(path, **params):
    """GET a backend route; fail the test readably if the host is unreachable."""
    url = f"{BACKEND_URL}{path}"
    try:
        return requests.get(url, params=params, timeout=Config.HTTP_TIMEOUT, headers=_HEADERS)
    except requests.RequestException as exc:
        pytest.fail(f"IDS-DRR backend unreachable: {url} - {type(exc).__name__}: {exc}")


def states_modules():
    """{state slug: [module slugs]} from the backend's getStates (authoritative for the frontend)."""
    try:
        response = requests.post(
            GRAPHQL_URL,
            json={"query": "{ getStates { slug modules } }"},
            timeout=Config.HTTP_TIMEOUT,
            headers=_HEADERS,
        )
        states = response.json()["data"]["getStates"]
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        pytest.fail(f"getStates failed against {GRAPHQL_URL}: {type(exc).__name__}: {exc}")
    return {s["slug"]: list(s.get("modules") or []) for s in states}


def gql(query, timeout=60):
    """POST a read-only GraphQL query; returns the raw response (callers inspect status/errors)."""
    try:
        return requests.post(
            GRAPHQL_URL, json={"query": query}, timeout=timeout, headers=_HEADERS
        )
    except requests.RequestException as exc:
        pytest.fail(f"IDS-DRR backend unreachable: {GRAPHQL_URL} - {type(exc).__name__}: {exc}")


def gql_data(query, timeout=60):
    """Run a query that must succeed; returns the `data` dict."""
    response = gql(query, timeout)
    assert response.status_code == 200, f"HTTP {response.status_code}: {response.text[:200]}"
    body = response.json()
    assert not body.get("errors"), f"GraphQL errors: {body['errors']}"
    return body["data"]


def latest_period(state_code, module):
    """Newest data period for a state+module (getDataTimePeriods is sorted newest first)."""
    rows = gql_data(
        f'{{ getDataTimePeriods(module: "{module}", stateCode: "{state_code}") {{ value }} }}'
    )["getDataTimePeriods"]
    return rows[0]["value"]


def state_module_pairs():
    """[(slug, code, module)] for every state/module the backend advertises."""
    states = gql_data("{ getStates { slug code modules } }")["getStates"]
    return [(s["slug"], s["code"], m) for s in states for m in s["modules"]]
