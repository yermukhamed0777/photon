"""Shared test fixtures.

The project avoids pytest's default temporary-directory factory because this
development sandbox restricts writes inside freshly created system temp
directories. The fixture below creates an ordinary workspace-local directory
that is removed after the test.
"""

from __future__ import annotations

import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def work_tmp() -> Iterator[Path]:
    path = PROJECT_ROOT / ".test-tmp" / uuid.uuid4().hex
    path.mkdir(parents=True)
    try:
        yield path
    finally:
        shutil.rmtree(path, ignore_errors=True)
