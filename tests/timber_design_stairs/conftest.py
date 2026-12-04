import sys

from compas.tolerance import TOL
import pytest


def pytest_collection_modifyitems(items):
    if sys.version_info >= (3, 10):
        return
    skip_occ = pytest.mark.skip(reason="OCC Brep backend is not available on Python 3.9")
    for item in items:
        if "requires_occ" in item.keywords:
            item.add_marker(skip_occ)


@pytest.fixture(autouse=True, scope="session")
def tolerance_session_default():
    TOL.reset()
    TOL.unit = "MM"


@pytest.fixture(autouse=True)
def reset_tolerance():
    """Reset the global tolerance before and after each test (stair geometry is in millimetres)."""
    TOL.reset()
    TOL.unit = "MM"
    yield
    TOL.reset()
    TOL.unit = "MM"
