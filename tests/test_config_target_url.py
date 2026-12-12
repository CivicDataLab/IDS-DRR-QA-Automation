"""The target URL picked by the workflow (TEST_URL) must be the one the suite uses."""
import importlib
import os
from unittest import mock

import pytest

import config.config as cfg


@pytest.fixture(autouse=True)
def _restore_real_config():
    """These tests reload Config under fake env; later tests in the same worker must see the real one."""
    yield
    from utils import basic_auth

    importlib.reload(cfg)
    importlib.reload(basic_auth)


def _base(env):
    with mock.patch.dict(os.environ, env, clear=True):
        return importlib.reload(cfg).Config.BASE_URL


def test_test_url_beats_dev_url_secret():
    assert _base({"TEST_URL": "https://prod.example", "DEV_URL": "https://dev.example"}) == "https://prod.example"


def test_falls_back_to_dev_url_then_url():
    assert _base({"DEV_URL": "https://dev.example", "URL": "https://x"}) == "https://dev.example"
    assert _base({"URL": "https://x"}) == "https://x"


def test_basic_auth_only_for_preview_target():
    from utils import basic_auth

    for target, expected in (("preview", True), ("prod", False), ("dev", False)):
        with mock.patch.dict(os.environ, {"TARGET_ENV": target, "HOME_URL_USERNAME": "u", "HOME_URL_PASSWORD": "p", "TEST_URL": "https://x.example"}, clear=True):
            importlib.reload(cfg)
            importlib.reload(basic_auth)
            assert basic_auth.enabled() is expected, target
