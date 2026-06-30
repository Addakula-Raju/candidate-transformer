"""Unit tests for the phone normalizer."""

from src.normalizers.phone_normalizer import normalize_phone, normalize_phones


class TestNormalizePhone:
    def test_bare_national_number_defaults_to_india(self) -> None:
        assert normalize_phone("9876543210") == "+919876543210"

    def test_parenthesized_dashed_format(self) -> None:
        assert normalize_phone("(987)-654-3210") == "+919876543210"

    def test_already_e164(self) -> None:
        assert normalize_phone("+919876543210") == "+919876543210"

    def test_grouped_with_internal_space(self) -> None:
        assert normalize_phone("+91 98765 12345") == "+919876512345"

    def test_empty_string_returns_none(self) -> None:
        assert normalize_phone("") is None

    def test_none_input_returns_none(self) -> None:
        assert normalize_phone(None) is None

    def test_invalid_number_returns_none(self) -> None:
        assert normalize_phone("not-a-phone-12") is None

    def test_too_short_number_returns_none(self) -> None:
        assert normalize_phone("12345") is None

    def test_custom_default_region(self) -> None:
        # A valid US national number, parsed with US as the default region.
        assert normalize_phone("(415) 555-2671", default_region="US") == "+14155552671"


class TestNormalizePhones:
    def test_deduplicates_after_normalization(self) -> None:
        result = normalize_phones(["9876543210", "(987)-654-3210", "+919876543210"])
        assert result == ["+919876543210"]

    def test_drops_invalid_entries_without_crashing(self) -> None:
        result = normalize_phones(["9876543210", "garbage", ""])
        assert result == ["+919876543210"]

    def test_empty_list_returns_empty_list(self) -> None:
        assert normalize_phones([]) == []

    def test_preserves_first_seen_order(self) -> None:
        result = normalize_phones(["9876543210", "8765432109"])
        assert result == ["+919876543210", "+918765432109"]
