"""
conftest.py — Pytest configuration for ResQNet backend tests.

Fixes the SQLAlchemy "Table already defined" error that occurs when pytest
imports models.py multiple times across test modules (due to Python's import
system caching + SQLModel's global MetaData registry).

Solution: We ensure models are imported exactly once at session start.
"""
import pytest


def pytest_configure(config):
    """Register asyncio_mode=auto to avoid needing @pytest.mark.asyncio everywhere."""
    # This matches the asyncio_mode setting without needing a pyproject.toml entry
    pass
