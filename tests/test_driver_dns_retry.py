import pytest
from selenium.common.exceptions import WebDriverException

from utils.driver_factory import DriverFactory


class FakeDriver:
    def __init__(self, failures, message="unknown error: net::ERR_NAME_NOT_RESOLVED"):
        self.failures, self.message, self.calls = failures, message, 0

    def get(self, url):
        self.calls += 1
        if self.calls <= self.failures:
            raise WebDriverException(self.message)
        return "ok"


def test_dns_failure_is_retried_until_it_resolves():
    d = FakeDriver(failures=2)
    DriverFactory.retry_dns_failures(d, delay=0)
    assert d.get("https://x") == "ok" and d.calls == 3


def test_persistent_dns_failure_still_raises():
    d = FakeDriver(failures=99)
    DriverFactory.retry_dns_failures(d, attempts=3, delay=0)
    with pytest.raises(WebDriverException):
        d.get("https://x")
    assert d.calls == 3


def test_other_errors_are_not_retried():
    d = FakeDriver(failures=99, message="unknown error: net::ERR_CONNECTION_REFUSED")
    DriverFactory.retry_dns_failures(d, delay=0)
    with pytest.raises(WebDriverException):
        d.get("https://x")
    assert d.calls == 1
