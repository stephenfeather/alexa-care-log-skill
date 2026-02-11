"""Entry model for health log entries."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Optional
from uuid import uuid4


class EntryType(str, Enum):
    """Types of log entries."""

    VITAL = "VITAL"
    ACTIVITY = "ACTIVITY"
    SYMPTOM = "SYMPTOM"
    SEIZURE = "SEIZURE"


class TimePrecision(str, Enum):
    """Precision level of parsed timestamps."""

    EXACT = "exact"  # Specific time provided
    PERIOD = "period"  # Named period like "this morning"
    APPROXIMATE = "approximate"  # Relative time like "2 hours ago"


class VitalType(str, Enum):
    """Types of vital signs."""

    BLOOD_PRESSURE = "blood_pressure"
    TEMPERATURE = "temperature"
    SPO2 = "spo2"
    HEART_RATE = "heart_rate"


class ActivityType(str, Enum):
    """Predefined activity categories."""

    # Daily Living
    MEAL = "meal"
    BATHROOM = "bathroom"
    SLEEP = "sleep"
    BATHING = "bathing"
    DRESSING = "dressing"

    # Health Events
    FALL = "fall"
    PAIN = "pain"
    CONFUSION = "confusion"
    MOBILITY_ASSISTANCE = "mobility_assistance"
    SEIZURE = "seizure"

    # Social/Emotional
    VISITOR = "visitor"
    PHONE_CALL = "phone_call"
    MOOD = "mood"
    AGITATION = "agitation"

    # Generic
    OTHER = "other"


@dataclass
class VitalData:
    """Data structure for vital sign entries."""

    vital_type: VitalType

    # Blood pressure
    systolic: Optional[int] = None
    diastolic: Optional[int] = None

    # Temperature
    temperature: Optional[float] = None
    temperature_unit: str = "F"  # F or C

    # SpO2
    spo2: Optional[int] = None
    supplemental_oxygen: Optional[str] = None  # "room air", "2 liters", etc.

    # Heart rate / Pulse
    heart_rate: Optional[int] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for DynamoDB storage."""
        data = {"vital_type": self.vital_type.value}

        if self.vital_type == VitalType.BLOOD_PRESSURE:
            data["systolic"] = self.systolic
            data["diastolic"] = self.diastolic
            if self.heart_rate:
                data["heart_rate"] = self.heart_rate
        elif self.vital_type == VitalType.TEMPERATURE:
            # DynamoDB requires Decimal, not float
            data["temperature"] = Decimal(str(self.temperature)) if self.temperature else None
            data["temperature_unit"] = self.temperature_unit
        elif self.vital_type == VitalType.SPO2:
            data["spo2"] = self.spo2
            if self.supplemental_oxygen:
                data["supplemental_oxygen"] = self.supplemental_oxygen
        elif self.vital_type == VitalType.HEART_RATE:
            data["heart_rate"] = self.heart_rate

        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VitalData":
        """Create from dictionary."""
        vital_type = VitalType(data["vital_type"])
        return cls(
            vital_type=vital_type,
            systolic=data.get("systolic"),
            diastolic=data.get("diastolic"),
            temperature=data.get("temperature"),
            temperature_unit=data.get("temperature_unit", "F"),
            spo2=data.get("spo2"),
            supplemental_oxygen=data.get("supplemental_oxygen"),
            heart_rate=data.get("heart_rate"),
        )


@dataclass
class SeizureData:
    """Data structure for seizure entries."""

    duration_minutes: Optional[float] = None
    severity: Optional[int] = None  # 1-5 scale
    notes: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for DynamoDB storage."""
        data = {}
        if self.duration_minutes is not None:
            data["duration_minutes"] = self.duration_minutes
        if self.severity is not None:
            data["severity"] = self.severity
        if self.notes:
            data["notes"] = self.notes
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SeizureData":
        """Create from dictionary."""
        return cls(
            duration_minutes=data.get("duration_minutes"),
            severity=data.get("severity"),
            notes=data.get("notes"),
        )


@dataclass
class Entry:
    """A health log entry."""

    household_id: str
    person_id: str
    person_name: str
    entry_type: EntryType
    raw_utterance: str

    # Timestamps
    parsed_timestamp: datetime
    logged_timestamp: datetime = field(default_factory=datetime.utcnow)
    time_precision: TimePrecision = TimePrecision.EXACT

    # Entry ID (generated)
    entry_id: str = field(default_factory=lambda: str(uuid4()))

    # Type-specific data
    vital_data: Optional[VitalData] = None
    activity_type: Optional[ActivityType] = None
    activity_notes: Optional[str] = None
    seizure_data: Optional[SeizureData] = None

    # Symptom/observation data
    symptom_text: Optional[str] = None
    keywords: list[str] = field(default_factory=list)

    # TTL for auto-deletion (Unix timestamp)
    ttl: Optional[int] = None

    @property
    def pk(self) -> str:
        """Partition key for DynamoDB."""
        return f"HOUSEHOLD#{self.household_id}"

    @property
    def sk(self) -> str:
        """Sort key for DynamoDB."""
        ts = self.logged_timestamp.strftime("%Y-%m-%dT%H:%M:%S.%f")
        return f"ENTRY#{ts}#{self.entry_id}"

    def to_dynamodb(self) -> dict[str, Any]:
        """Convert to DynamoDB item."""
        item = {
            "pk": self.pk,
            "sk": self.sk,
            "personId": self.person_id,
            "personName": self.person_name,
            "entryType": self.entry_type.value,
            "rawUtterance": self.raw_utterance,
            "parsedTimestamp": self.parsed_timestamp.isoformat(),
            "loggedTimestamp": self.logged_timestamp.isoformat(),
            "timePrecision": self.time_precision.value,
            "entryId": self.entry_id,
        }

        if self.vital_data:
            item["data"] = self.vital_data.to_dict()

        if self.activity_type:
            item["activityType"] = self.activity_type.value
            if self.activity_notes:
                item["activityNotes"] = self.activity_notes

        if self.seizure_data:
            item["data"] = self.seizure_data.to_dict()

        if self.symptom_text:
            item["symptomText"] = self.symptom_text

        if self.keywords:
            item["keywords"] = self.keywords

        if self.ttl:
            item["ttl"] = self.ttl

        return item

    @classmethod
    def from_dynamodb(cls, item: dict[str, Any]) -> "Entry":
        """Create from DynamoDB item."""
        # Parse pk and sk
        household_id = item["pk"].replace("HOUSEHOLD#", "")
        entry_type = EntryType(item["entryType"])

        # Parse vital or seizure data
        vital_data = None
        seizure_data = None
        if "data" in item:
            if entry_type == EntryType.VITAL:
                vital_data = VitalData.from_dict(item["data"])
            elif entry_type == EntryType.SEIZURE:
                seizure_data = SeizureData.from_dict(item["data"])

        # Parse activity type
        activity_type = None
        if "activityType" in item:
            activity_type = ActivityType(item["activityType"])

        return cls(
            household_id=household_id,
            person_id=item["personId"],
            person_name=item["personName"],
            entry_type=entry_type,
            raw_utterance=item["rawUtterance"],
            parsed_timestamp=datetime.fromisoformat(item["parsedTimestamp"]),
            logged_timestamp=datetime.fromisoformat(item["loggedTimestamp"]),
            time_precision=TimePrecision(item["timePrecision"]),
            entry_id=item["entryId"],
            vital_data=vital_data,
            activity_type=activity_type,
            activity_notes=item.get("activityNotes"),
            seizure_data=seizure_data,
            symptom_text=item.get("symptomText"),
            keywords=item.get("keywords", []),
            ttl=item.get("ttl"),
        )
