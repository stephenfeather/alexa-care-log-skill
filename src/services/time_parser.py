"""Natural language time parsing service."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple
from zoneinfo import ZoneInfo

from dateutil import parser as dateutil_parser
from dateutil.relativedelta import relativedelta

from models.entry import TimePrecision


@dataclass
class ParsedTime:
    """Result of parsing a time expression."""

    timestamp: datetime  # UTC timestamp
    precision: TimePrecision
    original_phrase: str


# Named time period definitions from spec
NAMED_PERIODS = {
    "this morning": (6, 0, 11, 59),  # 6:00 AM - 11:59 AM
    "morning": (6, 0, 11, 59),
    "this afternoon": (12, 0, 17, 59),  # 12:00 PM - 5:59 PM
    "afternoon": (12, 0, 17, 59),
    "this evening": (18, 0, 20, 59),  # 6:00 PM - 8:59 PM
    "evening": (18, 0, 20, 59),
    "tonight": (21, 0, 5, 59),  # 9:00 PM - 5:59 AM (next day for early hours)
    "last night": (21, 0, 5, 59),
    "night": (21, 0, 5, 59),
}

# Relative time patterns
RELATIVE_PATTERNS = [
    (r"(\d+)\s*hours?\s*ago", "hours"),
    (r"(\d+)\s*minutes?\s*ago", "minutes"),
    (r"(\d+)\s*mins?\s*ago", "minutes"),
    (r"(\d+)\s*days?\s*ago", "days"),
]


class TimeParser:
    """Parser for natural language time expressions."""

    def __init__(self, timezone: str = "America/New_York"):
        """
        Initialize the time parser.

        Args:
            timezone: IANA timezone string (e.g., "America/New_York")
        """
        try:
            self.tz = ZoneInfo(timezone)
        except KeyError:
            # Fallback to default if invalid timezone
            self.tz = ZoneInfo("America/New_York")
        self.timezone_str = timezone

    def parse(self, phrase: str) -> ParsedTime:
        """
        Parse a time expression and return UTC timestamp with precision.

        Args:
            phrase: Natural language time expression

        Returns:
            ParsedTime with UTC timestamp and precision indicator
        """
        if not phrase:
            # No time specified, use current time
            return ParsedTime(
                timestamp=datetime.now(timezone.utc),
                precision=TimePrecision.EXACT,
                original_phrase="",
            )

        phrase_lower = phrase.lower().strip()

        # Try named periods first
        parsed = self._try_named_period(phrase_lower)
        if parsed:
            return ParsedTime(
                timestamp=parsed,
                precision=TimePrecision.PERIOD,
                original_phrase=phrase,
            )

        # Try relative time patterns
        parsed = self._try_relative_time(phrase_lower)
        if parsed:
            return ParsedTime(
                timestamp=parsed,
                precision=TimePrecision.APPROXIMATE,
                original_phrase=phrase,
            )

        # Try "yesterday" variants
        parsed = self._try_yesterday(phrase_lower)
        if parsed:
            return ParsedTime(
                timestamp=parsed,
                precision=TimePrecision.APPROXIMATE,
                original_phrase=phrase,
            )

        # Try absolute time parsing with dateutil
        parsed = self._try_absolute_time(phrase)
        if parsed:
            return ParsedTime(
                timestamp=parsed,
                precision=TimePrecision.EXACT,
                original_phrase=phrase,
            )

        # Fallback to current time
        return ParsedTime(
            timestamp=datetime.now(timezone.utc),
            precision=TimePrecision.EXACT,
            original_phrase=phrase,
        )

    def _try_named_period(self, phrase: str) -> Optional[datetime]:
        """Try to parse a named time period."""
        # Don't match named periods for "yesterday morning" etc - those are handled by _try_yesterday
        if "yesterday" in phrase:
            return None

        for period_name, (start_h, start_m, end_h, end_m) in NAMED_PERIODS.items():
            if period_name in phrase:
                now = datetime.now(self.tz)

                # Use midpoint of the period
                if start_h > end_h:
                    # Overnight period (e.g., "tonight")
                    # If it's before 6am, assume last night
                    if now.hour < 6:
                        # Use yesterday's late evening
                        anchor = now.replace(
                            hour=22, minute=0, second=0, microsecond=0
                        ) - timedelta(days=1)
                    else:
                        # Use today's late evening
                        anchor = now.replace(
                            hour=22, minute=0, second=0, microsecond=0
                        )
                else:
                    # Regular period - use midpoint
                    mid_hour = (start_h + end_h) // 2
                    anchor = now.replace(
                        hour=mid_hour, minute=0, second=0, microsecond=0
                    )

                    # If the period has passed today, it might refer to yesterday
                    if "last" in phrase or (
                        now.hour > end_h and "this" not in phrase
                    ):
                        anchor = anchor - timedelta(days=1)

                # Convert to UTC
                return anchor.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

        return None

    def _try_relative_time(self, phrase: str) -> Optional[datetime]:
        """Try to parse relative time expressions like '2 hours ago'."""
        for pattern, unit in RELATIVE_PATTERNS:
            match = re.search(pattern, phrase)
            if match:
                amount = int(match.group(1))
                now = datetime.now(timezone.utc)

                if unit == "hours":
                    return now - timedelta(hours=amount)
                elif unit == "minutes":
                    return now - timedelta(minutes=amount)
                elif unit == "days":
                    return now - timedelta(days=amount)

        return None

    def _try_yesterday(self, phrase: str) -> Optional[datetime]:
        """Try to parse 'yesterday' expressions."""
        if "yesterday" not in phrase:
            return None

        now = datetime.now(self.tz)
        yesterday = now - timedelta(days=1)

        # Check for time of day
        if "morning" in phrase:
            anchor = yesterday.replace(hour=9, minute=0, second=0, microsecond=0)
        elif "afternoon" in phrase:
            anchor = yesterday.replace(hour=14, minute=0, second=0, microsecond=0)
        elif "evening" in phrase:
            anchor = yesterday.replace(hour=19, minute=0, second=0, microsecond=0)
        elif "night" in phrase:
            anchor = yesterday.replace(hour=21, minute=0, second=0, microsecond=0)
        else:
            # Default to noon
            anchor = yesterday.replace(hour=12, minute=0, second=0, microsecond=0)

        # Convert to UTC
        return anchor.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

    def _try_absolute_time(self, phrase: str) -> Optional[datetime]:
        """Try to parse absolute time expressions like 'at 8am' or '3:15 PM'."""
        try:
            # Extract time portion
            # Common patterns: "at 8am", "at 3:15 PM", "8 o'clock"
            time_patterns = [
                r"at\s+(\d{1,2}(?::\d{2})?\s*(?:am|pm)?)",
                r"(\d{1,2}:\d{2}\s*(?:am|pm)?)",
                r"(\d{1,2}\s*(?:am|pm))",
                r"(\d{1,2}\s*o'?clock)",
            ]

            time_str = None
            for pattern in time_patterns:
                match = re.search(pattern, phrase, re.IGNORECASE)
                if match:
                    time_str = match.group(1)
                    break

            if not time_str:
                return None

            # Parse the time
            parsed = dateutil_parser.parse(time_str, fuzzy=True)

            # Combine with today's date in local timezone
            now = datetime.now(self.tz)
            local_dt = now.replace(
                hour=parsed.hour,
                minute=parsed.minute,
                second=0,
                microsecond=0,
            )

            # If the time has passed today, it might refer to yesterday
            if local_dt > now and "yesterday" not in phrase.lower():
                # Keep today's date
                pass
            elif local_dt > now:
                local_dt = local_dt - timedelta(days=1)

            # Convert to UTC
            return local_dt.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

        except (ValueError, TypeError):
            return None

    def get_date_range(
        self, range_phrase: str
    ) -> Tuple[datetime, datetime]:
        """
        Parse a date range phrase for reports.

        Args:
            range_phrase: e.g., "last week", "past 3 days", "this month"

        Returns:
            Tuple of (start_datetime, end_datetime) in UTC
        """
        phrase = range_phrase.lower().strip()
        now = datetime.now(self.tz)
        end = now

        # Parse common range phrases
        if "last week" in phrase or "past week" in phrase:
            start = now - timedelta(days=7)
        elif "last month" in phrase or "past month" in phrase:
            start = now - relativedelta(months=1)
        elif "this week" in phrase:
            # Start of current week (Monday)
            start = now - timedelta(days=now.weekday())
            start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        elif "this month" in phrase:
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        elif "today" in phrase:
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        elif "yesterday" in phrase:
            start = (now - timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            end = start + timedelta(days=1)
        else:
            # Try to parse "past N days/weeks"
            match = re.search(r"(?:past|last)\s+(\d+)\s*(days?|weeks?|months?)", phrase)
            if match:
                amount = int(match.group(1))
                unit = match.group(2)
                if "day" in unit:
                    start = now - timedelta(days=amount)
                elif "week" in unit:
                    start = now - timedelta(weeks=amount)
                elif "month" in unit:
                    start = now - relativedelta(months=amount)
                else:
                    start = now - timedelta(days=7)  # Default to last week
            else:
                # Default to last week
                start = now - timedelta(days=7)

        # Convert to UTC
        start_utc = start.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
        end_utc = end.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

        return start_utc, end_utc
