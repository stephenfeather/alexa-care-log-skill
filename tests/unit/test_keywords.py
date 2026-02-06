"""Tests for keyword extraction."""

import pytest
from src.utils.keywords import extract_keywords, SYMPTOM_KEYWORDS


class TestExtractKeywords:
    """Tests for extract_keywords function."""

    def test_extracts_single_keyword(self):
        """Should extract a single symptom keyword."""
        result = extract_keywords("She has pain in her leg")
        assert "pain" in result

    def test_extracts_multiple_keywords(self):
        """Should extract multiple keywords."""
        result = extract_keywords("He feels dizzy and has a headache")
        assert "dizzy" in result
        assert "headache" in result

    def test_extracts_multi_word_phrases(self):
        """Should extract multi-word phrases."""
        result = extract_keywords("She is short of breath")
        assert "short of breath" in result

    def test_case_insensitive(self):
        """Should match keywords case-insensitively."""
        result = extract_keywords("She has PAIN and NAUSEA")
        assert "pain" in result
        assert "nausea" in result

    def test_returns_empty_for_no_keywords(self):
        """Should return empty list when no keywords found."""
        result = extract_keywords("She ate breakfast this morning")
        assert result == []

    def test_returns_empty_for_empty_input(self):
        """Should return empty list for empty input."""
        result = extract_keywords("")
        assert result == []

    def test_returns_empty_for_none_input(self):
        """Should return empty list for None input."""
        result = extract_keywords(None)
        assert result == []

    def test_deduplicates_keywords(self):
        """Should not return duplicate keywords."""
        result = extract_keywords("pain pain pain everywhere pain")
        assert result.count("pain") == 1

    def test_returns_sorted_list(self):
        """Should return keywords in sorted order."""
        result = extract_keywords("tired and dizzy with pain")
        assert result == sorted(result)

    def test_handles_rough_night_phrase(self):
        """Should extract 'rough night' as a keyword."""
        result = extract_keywords("She had a rough night")
        assert "rough night" in result


class TestSymptomKeywords:
    """Tests for the keyword set."""

    def test_contains_pain_keywords(self):
        """Should contain pain-related keywords."""
        pain_words = ["pain", "ache", "sore", "hurt", "cramp"]
        for word in pain_words:
            assert word in SYMPTOM_KEYWORDS

    def test_contains_gi_keywords(self):
        """Should contain GI-related keywords."""
        gi_words = ["nausea", "vomiting", "diarrhea", "constipation"]
        for word in gi_words:
            assert word in SYMPTOM_KEYWORDS

    def test_contains_respiratory_keywords(self):
        """Should contain respiratory keywords."""
        resp_words = ["cough", "wheeze", "congestion"]
        for word in resp_words:
            assert word in SYMPTOM_KEYWORDS

    def test_contains_neurological_keywords(self):
        """Should contain neurological keywords."""
        neuro_words = ["dizzy", "headache", "confused"]
        for word in neuro_words:
            assert word in SYMPTOM_KEYWORDS

    def test_contains_general_keywords(self):
        """Should contain general symptom keywords."""
        general_words = ["tired", "weak", "fever", "chills", "swelling"]
        for word in general_words:
            assert word in SYMPTOM_KEYWORDS
