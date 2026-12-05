"""
IDS-DRR backend GET /chart-types/<chart_type>: simplified GeoJSON the frontend
registers with echarts (Details/index.tsx). Read-only.

CONFIGURED_TYPES lists the [[chart_types]] entries known to be configured on
dev (config.toml is not readable over the API); add new ones as they ship.

Run:
    pytest tests/test_drr_chart_types.py -v
"""

import pytest
import requests

from config.config import Config
from utils import idsdrr_backend

CONFIGURED_TYPES = ["ASSAM_DISTRICT"]

pytestmark = pytest.mark.flow


@pytest.mark.parametrize("chart_type", CONFIGURED_TYPES)
class TestConfiguredChartType:
    def test_returns_feature_collection(self, chart_type):
        response = idsdrr_backend.get(f"/chart-types/{chart_type}")
        assert response.status_code == 200
        assert response.headers["Content-Type"].startswith("application/json")
        body = response.json()
        assert body["type"] == "FeatureCollection"
        assert body["features"], "no features: geographies missing simple_geom?"

    def test_features_match_echarts_register_map_contract(self, chart_type):
        features = idsdrr_backend.get(f"/chart-types/{chart_type}").json()["features"]
        names = []
        for f in features:
            assert f["type"] == "Feature"
            assert f["geometry"]["type"] in ("Polygon", "MultiPolygon")
            assert f["geometry"]["coordinates"]
            name = f["properties"]["name"]
            assert name and name == name.upper(), f"name not uppercase: {name!r}"
            names.append(name)
        assert len(names) == len(set(names)), "duplicate feature names"

    def test_district_names_match_get_district_rev_circle(self, chart_type):
        """Every map feature corresponds to a district the data API knows"""
        features = idsdrr_backend.get(f"/chart-types/{chart_type}").json()["features"]
        rows = idsdrr_backend.gql_data(
            '{ getDistrictRevCircle(geoFilter: {code: ["18"], type: "district"}) }'
        )["getDistrictRevCircle"]
        known = {r["district"].upper() for r in rows}
        assert {f["properties"]["name"] for f in features} == known


@pytest.mark.negative
class TestUnknownChartType:
    def test_unknown_type_is_404(self):
        assert idsdrr_backend.get("/chart-types/QA_NO_SUCH_TYPE").status_code == 404

    def test_lowercase_name_is_not_matched(self):
        assert idsdrr_backend.get("/chart-types/assam_district").status_code == 404

    @pytest.mark.xfail(
        strict=True,
        reason="DRR-API: /chart-types 404 is Django's HTML page, inconsistent with the JSON errors of /raster",
    )
    def test_unknown_type_404_is_json(self):
        response = idsdrr_backend.get("/chart-types/QA_NO_SUCH_TYPE")
        assert response.headers["Content-Type"].startswith("application/json")

    def test_post_is_refused(self):
        response = requests.post(
            f"{idsdrr_backend.BACKEND_URL}/chart-types/ASSAM_DISTRICT", timeout=Config.HTTP_TIMEOUT
        )
        assert response.status_code in (403, 405)
