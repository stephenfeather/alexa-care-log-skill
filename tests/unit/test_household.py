"""Tests for household ID derivation."""

import pytest
from src.utils.household import derive_household_id


class TestDeriveHouseholdId:
    """Tests for derive_household_id function."""

    def test_returns_16_char_string(self):
        """Should return a 16-character string."""
        result = derive_household_id("amzn1.ask.account.ABCDEF123456")
        assert len(result) == 16
        assert isinstance(result, str)

    def test_consistent_for_same_input(self):
        """Should return same ID for same input."""
        user_id = "amzn1.ask.account.TESTUSER123"
        result1 = derive_household_id(user_id)
        result2 = derive_household_id(user_id)
        assert result1 == result2

    def test_different_for_different_inputs(self):
        """Should return different IDs for different inputs."""
        result1 = derive_household_id("amzn1.ask.account.USER1")
        result2 = derive_household_id("amzn1.ask.account.USER2")
        assert result1 != result2

    def test_is_hex_string(self):
        """Should return valid hex characters only."""
        result = derive_household_id("amzn1.ask.account.TEST")
        assert all(c in "0123456789abcdef" for c in result)

    def test_raises_on_empty_input(self):
        """Should raise ValueError for empty input."""
        with pytest.raises(ValueError):
            derive_household_id("")

    def test_raises_on_none_input(self):
        """Should raise ValueError for None input."""
        with pytest.raises(ValueError):
            derive_household_id(None)
