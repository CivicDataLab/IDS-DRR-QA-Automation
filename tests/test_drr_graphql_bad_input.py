"""
IDS-DRR backend GraphQL: malformed / invalid requests must be rejected cleanly
(an `errors` array, never an HTTP 5xx and never an internal Python message).

Run:
    pytest tests/test_drr_graphql_bad_input.py -v
"""

import pytest
import requests

from config.config import Config
from utils import idsdrr_backend
from utils.idsdrr_backend import gql

pytestmark = [pytest.mark.negative, pytest.mark.flow]

BAD_QUERIES = [
    pytest.param("{ getStates {", id="syntax-error"),
    pytest.param("{ qaNoSuchField }", id="unknown-root-field"),
    pytest.param("{ getStates { qaNoSuchField } }", id="unknown-subfield"),
    pytest.param("{ districtViewData }", id="missing-required-args"),
    pytest.param("{ getStates { slug } ", id="unclosed-brace"),
    pytest.param('{ getDataTimePeriods(module: 5) { value } }', id="wrong-arg-type"),
]


class TestRejectedQueries:
    @pytest.mark.parametrize("query", BAD_QUERIES)
    def test_error_response_not_server_error(self, query):
        response = gql(query)
        assert response.status_code < 500, f"HTTP {response.status_code}: {response.text[:200]}"
        body = response.json()
        assert body.get("errors"), f"no errors reported: {str(body)[:200]}"
        assert not body.get("data"), f"data returned alongside errors: {str(body)[:200]}"

    @pytest.mark.xfail(
        strict=True,
        reason="DRR-API: invalid GraphQL documents answer HTTP 200 instead of 400",
    )
    @pytest.mark.parametrize("query", BAD_QUERIES)
    def test_invalid_document_is_http_400(self, query):
        assert gql(query).status_code == 400

    def test_missing_variable_is_reported(self):
        response = gql("query($f: GeoFilter!) { getDistrictRevCircle(geoFilter: $f) }")
        assert response.status_code < 500
        assert "$f" in response.json()["errors"][0]["message"]


class TestRejectedTransport:
    def _post(self, **kwargs):
        try:
            return requests.post(
                idsdrr_backend.GRAPHQL_URL, timeout=Config.HTTP_TIMEOUT, **kwargs
            )
        except requests.RequestException as exc:
            pytest.fail(f"backend unreachable: {exc}")

    def test_non_json_body_is_400(self):
        response = self._post(data="not json", headers={"Content-Type": "application/json"})
        assert response.status_code == 400

    def test_empty_object_body_is_400(self):
        assert self._post(json={}).status_code == 400


class TestInternalErrorsDoNotLeak:
    @pytest.mark.xfail(
        strict=True,
        reason="DRR-API: getDistrictRevCircle without `type` leaks a Python AttributeError message",
    )
    def test_omitted_geo_type_is_clean_error_or_empty(self):
        response = gql('{ getDistrictRevCircle(geoFilter: {code: ["18"]}) }')
        assert response.status_code < 500
        text = response.text
        assert "UnsetType" not in text and "AttributeError" not in text, text[:200]
