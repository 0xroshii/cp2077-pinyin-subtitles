import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from build_pinyin_subs import PinyinConverter  # noqa: E402


@pytest.fixture(scope="session")
def converter():
    return PinyinConverter("marks")
