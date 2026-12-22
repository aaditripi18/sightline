"""Windows' own fonts are not redistributed, so elsewhere the tests draw those pages in a bundled font."""
import os
from pathlib import Path

import pytest

from experiments import docs
from sightline.crops import FONTS

real = docs.font_path


@pytest.fixture(autouse=True, scope="session")
def fonts():
    def path(name):
        found = real(name)
        missing = not Path(found).exists() or ("Windows" in found and os.environ.get("NO_WINDOWS_FONTS"))
        return str(FONTS / "LiberationSans-Regular.ttf") if missing else found
    docs.font_path = path
    yield
    docs.font_path = real
