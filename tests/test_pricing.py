"""Tests for tripwire.pricing."""

from tripwire import pricing


def test_default_pricing_table_is_found():
    assert pricing._DEFAULT_PATH.is_file()
    table = pricing.load_pricing()
    assert "gpt-4o" in table
