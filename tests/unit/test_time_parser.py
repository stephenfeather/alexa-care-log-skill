"""Tests for natural language time parsing."""

import pytest
from datetime import datetime, timedelta, timezone
from freezegun import freeze_time
from services.time_parser import TimeParser, ParsedTime
from models.entry import TimePrecision


class TestTimeParser:
    """Tests for TimeParser class."""

    @pytest.fixture
    def parser(self):
        """Create a time parser with fixed timezone."""
        return TimeParser("America/New_York")

    def test_empty_phrase_returns_current_time(self, parser):
        """Should return current time for empty phrase."""
        result = parser.parse("")
        assert result.precision == TimePrecision.EXACT
        # Should be within a few seconds of now
        diff = abs((result.timestamp - datetime.now(timezone.utc)).total_seconds())
        assert diff < 5

    def test_none_phrase_returns_current_time(self, parser):
        """Should return current time for None phrase."""
        result = parser.parse(None)
        assert result.precision == TimePrecision.EXACT


class TestRelativeTime:
    """Tests for relative time parsing."""

    @pytest.fixture
    def parser(self):
        return TimeParser("America/New_York")

    @freeze_time("2024-01-15 14:00:00")
    def test_hours_ago(self, parser):
        """Should parse '2 hours ago'."""
        result = parser.parse("2 hours ago")
        assert result.precision == TimePrecision.APPROXIMATE
        # Should be approximately 2 hours before frozen time
        expected = datetime(2024, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
        diff = abs((result.timestamp - expected).total_seconds())
        assert diff < 60  # Within a minute

    @freeze_time("2024-01-15 14:00:00")
    def test_minutes_ago(self, parser):
        """Should parse '30 minutes ago'."""
        result = parser.parse("30 minutes ago")
        assert result.precision == TimePrecision.APPROXIMATE
        expected = datetime(2024, 1, 15, 13, 30, 0, tzinfo=timezone.utc)
        diff = abs((result.timestamp - expected).total_seconds())
        assert diff < 60

    @freeze_time("2024-01-15 14:00:00")
    def test_mins_ago_shorthand(self, parser):
        """Should parse '15 mins ago'."""
        result = parser.parse("15 mins ago")
        assert result.precision == TimePrecision.APPROXIMATE

    @freeze_time("2024-01-15 14:00:00")
    def test_days_ago(self, parser):
        """Should parse '3 days ago'."""
        result = parser.parse("3 days ago")
        assert result.precision == TimePrecision.APPROXIMATE


class TestNamedPeriods:
    """Tests for named time period parsing."""

    @pytest.fixture
    def parser(self):
        return TimeParser("America/New_York")

    @freeze_time("2024-01-15 14:00:00")
    def test_this_morning(self, parser):
        """Should parse 'this morning' to morning time."""
        result = parser.parse("this morning")
        assert result.precision == TimePrecision.PERIOD
        # Timestamp is UTC - morning in EST (6-12) converts to UTC (11-17)
        # Just verify we got a timestamp on the right day
        assert result.timestamp.day == 15

    @freeze_time("2024-01-15 14:00:00")
    def test_this_afternoon(self, parser):
        """Should parse 'this afternoon' to afternoon time."""
        result = parser.parse("this afternoon")
        assert result.precision == TimePrecision.PERIOD

    @freeze_time("2024-01-15 14:00:00")
    def test_this_evening(self, parser):
        """Should parse 'this evening' to evening time."""
        result = parser.parse("this evening")
        assert result.precision == TimePrecision.PERIOD

    @freeze_time("2024-01-15 10:00:00")
    def test_last_night(self, parser):
        """Should parse 'last night' to previous night."""
        result = parser.parse("last night")
        assert result.precision == TimePrecision.PERIOD
        # Should be before today
        assert result.timestamp.day <= 15

    def test_stores_original_phrase(self, parser):
        """Should store the original phrase."""
        result = parser.parse("this morning")
        assert result.original_phrase == "this morning"


class TestAbsoluteTime:
    """Tests for absolute time parsing."""

    @pytest.fixture
    def parser(self):
        return TimeParser("America/New_York")

    @freeze_time("2024-01-15 14:00:00")
    def test_at_time_am(self, parser):
        """Should parse 'at 8am'."""
        result = parser.parse("at 8am")
        assert result.precision == TimePrecision.EXACT
        # Hour should be 8 in local time (converted to UTC)
        # 8am EST = 13:00 UTC
        assert result.timestamp.hour in [8, 13]

    @freeze_time("2024-01-15 14:00:00")
    def test_at_time_pm(self, parser):
        """Should parse 'at 3:15 PM'."""
        result = parser.parse("at 3:15 PM")
        assert result.precision == TimePrecision.EXACT

    @freeze_time("2024-01-15 14:00:00")
    def test_time_without_at(self, parser):
        """Should parse '8am' without 'at'."""
        result = parser.parse("8am")
        assert result.precision == TimePrecision.EXACT


class TestYesterday:
    """Tests for yesterday parsing."""

    @pytest.fixture
    def parser(self):
        return TimeParser("America/New_York")

    @freeze_time("2024-01-15 14:00:00")
    def test_yesterday(self, parser):
        """Should parse 'yesterday'."""
        result = parser.parse("yesterday")
        assert result.precision == TimePrecision.APPROXIMATE
        # Should be on the 14th
        assert result.timestamp.day == 14

    @freeze_time("2024-01-15 14:00:00")
    def test_yesterday_morning(self, parser):
        """Should parse 'yesterday morning'."""
        result = parser.parse("yesterday morning")
        assert result.precision == TimePrecision.APPROXIMATE
        assert result.timestamp.day == 14


class TestDateRange:
    """Tests for date range parsing."""

    @pytest.fixture
    def parser(self):
        return TimeParser("America/New_York")

    @freeze_time("2024-01-15 14:00:00")
    def test_last_week(self, parser):
        """Should parse 'last week' to 7 day range."""
        start, end = parser.get_date_range("last week")
        diff = (end - start).days
        assert 6 <= diff <= 8  # Approximately 7 days

    @freeze_time("2024-01-15 14:00:00")
    def test_past_3_days(self, parser):
        """Should parse 'past 3 days'."""
        start, end = parser.get_date_range("past 3 days")
        diff = (end - start).days
        assert 2 <= diff <= 4

    @freeze_time("2024-01-15 14:00:00")
    def test_this_month(self, parser):
        """Should parse 'this month'."""
        start, end = parser.get_date_range("this month")
        assert start.day == 1
        assert start.month == 1

    @freeze_time("2024-01-15 14:00:00")
    def test_today(self, parser):
        """Should parse 'today'."""
        start, end = parser.get_date_range("today")
        # Start is midnight local time converted to UTC
        # For EST (UTC-5), midnight local = 05:00 UTC
        assert start.day in [14, 15]  # Could be previous day in UTC
        assert start.month == 1
