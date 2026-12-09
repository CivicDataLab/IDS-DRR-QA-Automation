"""The target URL picked by the workflow (TEST_URL) must be the one the suite uses."""
import importlib
import os
from unittest import mock

import config.config as cfg


def _base(env):
    with mock.patch.dict(os.environ, env, clear=True):
        return importlib.reload(cfg).Config.BASE_URL


def test_test_url_beats_dev_url_secret():
    assert _base({"TEST_URL": "https://prod.example", "DEV_URL": "https://dev.example"}) == "https://prod.example"


def test_falls_back_to_dev_url_then_url():
    assert _base({"DEV_URL": "https://dev.example", "URL": "https://x"}) == "https://dev.example"
    assert _base({"URL": "https://x"}) == "https://x"
