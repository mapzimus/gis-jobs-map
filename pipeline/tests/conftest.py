"""Shared pytest fixtures."""

from __future__ import annotations

import pytest

from gisjobs import atsboards


@pytest.fixture(autouse=True)
def _clear_board_cache():
    """Drop the memoized ATS board payloads around every test.

    ``atsboards.fetch_board`` is ``lru_cache``d so one refresh fetches each
    board once. Left alone in a test run that cache leaks: a board populated
    by a mocked HTTP call would be served to a later test that patched a
    different response, or none at all.
    """
    atsboards.fetch_board.cache_clear()
    yield
    atsboards.fetch_board.cache_clear()
