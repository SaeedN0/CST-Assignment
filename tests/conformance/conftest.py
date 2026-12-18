import pytest


@pytest.fixture(autouse=True)
def _unpin_clock():
    from app.domain import clock
    before = clock._pinned
    yield
    clock.pin(before)
