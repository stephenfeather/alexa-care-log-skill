"""Person model for household members."""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Optional
from uuid import uuid4


@dataclass
class VitalThresholds:
    """Vital sign threshold configuration per person."""

    # Blood pressure (mmHg)
    bp_systolic_high: int = 140
    bp_systolic_low: int = 90
    bp_diastolic_high: int = 90
    bp_diastolic_low: int = 60

    # Temperature (Fahrenheit - will convert for Celsius)
    temp_high_f: float = 99.5
    temp_low_f: float = 97.0

    # SpO2 (percentage)
    spo2_low: int = 94

    # Heart rate (bpm)
    pulse_high: int = 100
    pulse_low: int = 60

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for DynamoDB storage."""
        return {
            "bp_systolic_high": self.bp_systolic_high,
            "bp_systolic_low": self.bp_systolic_low,
            "bp_diastolic_high": self.bp_diastolic_high,
            "bp_diastolic_low": self.bp_diastolic_low,
            "temp_high_f": Decimal(str(self.temp_high_f)),
            "temp_low_f": Decimal(str(self.temp_low_f)),
            "spo2_low": self.spo2_low,
            "pulse_high": self.pulse_high,
            "pulse_low": self.pulse_low,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "VitalThresholds":
        """Create from dictionary."""
        return cls(
            bp_systolic_high=data.get("bp_systolic_high", 140),
            bp_systolic_low=data.get("bp_systolic_low", 90),
            bp_diastolic_high=data.get("bp_diastolic_high", 90),
            bp_diastolic_low=data.get("bp_diastolic_low", 60),
            temp_high_f=data.get("temp_high_f", 99.5),
            temp_low_f=data.get("temp_low_f", 97.0),
            spo2_low=data.get("spo2_low", 94),
            pulse_high=data.get("pulse_high", 100),
            pulse_low=data.get("pulse_low", 60),
        )

    @property
    def temp_high_c(self) -> float:
        """Get high temperature threshold in Celsius."""
        return round((self.temp_high_f - 32) * 5 / 9, 1)

    @property
    def temp_low_c(self) -> float:
        """Get low temperature threshold in Celsius."""
        return round((self.temp_low_f - 32) * 5 / 9, 1)


# Default thresholds based on medical standard ranges from spec
DEFAULT_THRESHOLDS = VitalThresholds()


@dataclass
class Person:
    """A household member being tracked."""

    name: str
    person_id: str = field(default_factory=lambda: str(uuid4()))
    aliases: list[str] = field(default_factory=list)
    thresholds: VitalThresholds = field(default_factory=VitalThresholds)

    def matches_name(self, query: str) -> bool:
        """Check if this person matches a name or alias (case-insensitive)."""
        query_lower = query.lower().strip()
        if self.name.lower() == query_lower:
            return True
        return any(alias.lower() == query_lower for alias in self.aliases)

    def add_alias(self, alias: str) -> None:
        """Add an alias for this person."""
        alias = alias.strip()
        if alias.lower() not in [a.lower() for a in self.aliases]:
            self.aliases.append(alias)

    def to_dynamodb(self, household_id: str) -> dict[str, Any]:
        """Convert to DynamoDB item."""
        return {
            "pk": f"HOUSEHOLD#{household_id}",
            "sk": f"PERSON#{self.person_id}",
            "personId": self.person_id,
            "name": self.name,
            "aliases": self.aliases,
            "thresholds": self.thresholds.to_dict(),
        }

    @classmethod
    def from_dynamodb(cls, item: dict[str, Any]) -> "Person":
        """Create from DynamoDB item."""
        thresholds = VitalThresholds()
        if "thresholds" in item:
            thresholds = VitalThresholds.from_dict(item["thresholds"])

        return cls(
            name=item["name"],
            person_id=item["personId"],
            aliases=item.get("aliases", []),
            thresholds=thresholds,
        )
