"""
IDS-DRR backend raster routes, happy paths (error paths live in test_raster_api.py):
/raster/metadata, /raster/value, /raster/tiles/<z>/<x>/<y>.png.

Uses the heat land-surface-temperature layer for Assam (the raster-enabled
indicator on dev) at its newest heat period. Read-only GETs.

Run:
    pytest tests/test_drr_raster_happy_path.py -v
"""

import json
import re

import pytest
import requests

from config.config import Config
from utils import idsdrr_backend
from utils.idsdrr_backend import latest_period

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
# A point inside Assam (Guwahati area) and one far outside the raster.
INSIDE = {"lat": "26.1", "lng": "91.7"}
OUTSIDE = {"lat": "0", "lng": "0"}


@pytest.fixture(scope="module")
def layer():
    return {
        "module": "heat",
        "indicator": "land-surface-temperature",
        "geography_code": "18",
        "period": latest_period("18", "heat"),
    }


pytestmark = pytest.mark.flow


class TestRasterMetadata:
    def test_tilejson_shape(self, layer):
        response = idsdrr_backend.get("/raster/metadata", **layer)
        assert response.status_code == 200
        assert response.headers["Content-Type"].startswith("application/json")
        meta = response.json()
        for key in ("module", "indicator", "geography_code", "period", "file"):
            assert meta[key] == layer.get(key, meta[key]) and meta[key], key
        west, south, east, north = meta["bounds"]
        assert west < east and south < north
        assert meta["value_min"] < meta["value_max"]
        assert isinstance(meta["raster_polarity"], bool)

    def test_tiles_template_keeps_literal_placeholders(self, layer):
        meta = idsdrr_backend.get("/raster/metadata", **layer).json()
        (tiles,) = meta["tiles"]
        assert "/raster/tiles/{z}/{x}/{y}.png?" in tiles, tiles
        assert "%7B" not in tiles, f"placeholders are URL-encoded: {tiles}"
        for name, value in layer.items():
            assert f"{name}={value}" in tiles

    @pytest.mark.xfail(
        strict=True,
        reason="DRR-API: raster metadata tiles URL is http:// although the API is served over https",
    )
    def test_tiles_url_uses_https(self, layer):
        meta = idsdrr_backend.get("/raster/metadata", **layer).json()
        assert meta["tiles"][0].startswith("https://"), meta["tiles"][0]

    def test_district_level_request_is_clipped(self, layer):
        meta = idsdrr_backend.get(
            "/raster/metadata", **{**layer, "geography_code": "18-309"}
        ).json()
        state = idsdrr_backend.get("/raster/metadata", **layer).json()
        assert meta["clip_to_geography"] is True
        assert state["clip_to_geography"] is False
        w, s, e, n = meta["bounds"]
        sw, ss, se, sn = state["bounds"]
        assert (e - w) < (se - sw) and (n - s) < (sn - ss), "district bounds not inside state"

    @pytest.mark.negative
    @pytest.mark.parametrize("missing", ["module", "indicator", "geography_code", "period"])
    def test_missing_param_is_400_naming_it(self, layer, missing):
        params = {k: v for k, v in layer.items() if k != missing}
        response = idsdrr_backend.get("/raster/metadata", **params)
        assert response.status_code == 400
        assert missing in response.json()["error"]

    @pytest.mark.negative
    def test_period_without_raster_is_json_404(self, layer):
        response = idsdrr_backend.get("/raster/metadata", **{**layer, "period": "1999_01"})
        assert response.status_code == 404
        assert response.json()["error"]


class TestRasterValue:
    def test_point_inside_returns_value_within_range(self, layer):
        body = idsdrr_backend.get("/raster/value", **layer, **INSIDE).json()
        assert body["inside_raster"] is True
        assert body["value_min"] <= body["value"] <= body["value_max"]
        assert (body["lat"], body["lng"]) == (26.1, 91.7)

    def test_point_outside_raster_is_null_not_error(self, layer):
        response = idsdrr_backend.get("/raster/value", **layer, **OUTSIDE)
        assert response.status_code == 200
        body = response.json()
        assert body["value"] is None and body["inside_raster"] is False

    @pytest.mark.negative
    @pytest.mark.parametrize("missing", ["lat", "lng"])
    def test_missing_coordinate_is_400_naming_it(self, layer, missing):
        coords = {k: v for k, v in INSIDE.items() if k != missing}
        response = idsdrr_backend.get("/raster/value", **layer, **coords)
        assert response.status_code == 400
        assert missing in response.json()["error"]

    @pytest.mark.negative
    @pytest.mark.xfail(
        strict=True,
        reason="DRR-API: raster/value accepts lat=999 (out of range) with HTTP 200 instead of 400",
    )
    def test_out_of_range_latitude_is_400(self, layer):
        response = idsdrr_backend.get("/raster/value", **layer, lat="999", lng="91.7")
        assert response.status_code == 400

    @pytest.mark.negative
    @pytest.mark.xfail(
        strict=True,
        reason="DRR-API: raster/value accepts lng=nan and answers with invalid JSON (bare NaN)",
    )
    def test_nan_coordinate_is_rejected_or_valid_json(self, layer):
        response = idsdrr_backend.get("/raster/value", **layer, lat="26", lng="nan")
        if response.status_code == 200:
            json.loads(
                response.text,
                parse_constant=lambda c: pytest.fail(f"non-standard JSON constant {c}"),
            )
        else:
            assert response.status_code == 400


class TestRasterTiles:
    @pytest.mark.parametrize("zxy", ["5/24/13", "1/0/0", "10/780/430"])
    def test_tile_is_png(self, layer, zxy):
        response = idsdrr_backend.get(f"/raster/tiles/{zxy}.png", **layer)
        assert response.status_code == 200
        assert response.headers["Content-Type"] == "image/png"
        assert response.content.startswith(PNG_MAGIC)
        assert len(response.content) > 67, "PNG has no pixel data"

    def test_tile_outside_the_layer_is_still_a_valid_png(self, layer):
        response = idsdrr_backend.get("/raster/tiles/5/0/0.png", **layer)
        assert response.status_code == 200
        assert response.content.startswith(PNG_MAGIC)

    @pytest.mark.negative
    def test_missing_params_is_json_400(self):
        response = idsdrr_backend.get("/raster/tiles/5/24/13.png")
        assert response.status_code == 400
        assert "Missing query params" in response.json()["error"]

    @pytest.mark.negative
    def test_non_numeric_tile_coordinate_is_404(self, layer):
        assert idsdrr_backend.get("/raster/tiles/a/b/c.png", **layer).status_code == 404


class TestRasterMethods:
    @pytest.mark.negative
    @pytest.mark.parametrize(
        "path", ["/raster/metadata", "/raster/value", "/raster/tiles/5/24/13.png"]
    )
    def test_non_get_is_refused(self, layer, path):
        response = requests.post(
            f"{idsdrr_backend.BACKEND_URL}{path}", params=layer, timeout=Config.HTTP_TIMEOUT
        )
        # 405 from require_GET, or 403 when Django's CSRF check fires first; never a success.
        assert response.status_code in (403, 405), response.status_code
