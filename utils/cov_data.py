"""Helpers for tests/test_cov_data_*.py: visible state x module matrix and raw GraphQL access."""

import pytest

from config.config import Config
from utils import drr_data as d

KEYS = [k for k in d.MODULES if Config.state_is_visible(k)]
SM = [(k, m) for k in KEYS for m in d.MODULES[k]]


def xf(title):
    return pytest.mark.xfail(strict=True, reason=f"DRR-DATA: {title}")


def cases(items, defects=None):
    """Parametrize helper: items are states or (state, module); defects maps item -> xfail title."""
    defects = defects or {}
    out = []
    for it in items:
        marks = [xf(defects[it])] if it in defects else []
        ident = "-".join(it) if isinstance(it, tuple) else it
        out.append(pytest.param(*(it if isinstance(it, tuple) else (it,)), id=ident, marks=marks))
    return out


def ctx(key, module):
    """(served state, first served indicator slug, served periods newest first) for a state/module."""
    s = d.served_state(key)
    inds = d.served_module_indicators(s["code"], module)
    assert inds, f"{key}/{module}: no indicators served"
    periods = d.served_periods(s["code"], module)
    # first indicator that has latest-period rows (prod can serve an indicator before its data lands)
    slug = next((i["slug"] for i in inds if d.served_values(s["code"], module, i["slug"], periods[0])), None)
    if slug is None:
        pytest.skip(f"{key}/{module}: no indicator has data at {periods[0]} on this environment")
    return s, slug, periods


def q(op, slug, module, period, code, geo_type=None, extra=""):
    ty = ',type:"%s"' % geo_type if geo_type else ""
    return '{ %s(indcFilter:{slug:"%s",module:"%s"}, dataFilter:{dataPeriod:"%s"%s}, geoFilter:{code:["%s"]%s}) }' % (
        op, slug, module, period, extra, code, ty,
    )


def run(query):
    """Execute and return (data, errors); transport failures fail the test."""
    r = d.gql(query)
    return r.get("data") or {}, r.get("errors")
