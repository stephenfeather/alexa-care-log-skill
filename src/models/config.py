"""Configuration models for household settings."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional


@dataclass
class EmailVerification:
    """Temporary email verification state."""

    pending_email: str
    verification_code: str
    expires_at: datetime
    attempts: int = 0

    # Rate limiting
    MAX_ATTEMPTS: int = 3
    COOLDOWN_MINUTES: int = 10
    CODE_EXPIRY_MINUTES: int = 15

    def is_expired(self) -> bool:
        """Check if the verification code has expired."""
        return datetime.now(timezone.utc) > self.expires_at

    def is_rate_limited(self) -> bool:
        """Check if too many attempts have been made."""
        return self.attempts >= self.MAX_ATTEMPTS

    def to_dynamodb(self, household_id: str) -> dict[str, Any]:
        """Convert to DynamoDB item."""
        return {
            "pk": f"HOUSEHOLD#{household_id}",
            "sk": "EMAIL_VERIFY",
            "pendingEmail": self.pending_email,
            "verificationCode": self.verification_code,
            "expiresAt": int(self.expires_at.timestamp()),
            "attempts": self.attempts,
        }

    @classmethod
    def from_dynamodb(cls, item: dict[str, Any]) -> "EmailVerification":
        """Create from DynamoDB item."""
        return cls(
            pending_email=item["pendingEmail"],
            verification_code=item["verificationCode"],
            expires_at=datetime.fromtimestamp(int(item["expiresAt"])),
            attempts=item.get("attempts", 0),
        )


@dataclass
class HouseholdConfig:
    """Household-level configuration."""

    household_id: str

    # Primary person (default when context unclear)
    primary_person_id: Optional[str] = None

    # Temperature unit preference
    temperature_unit: str = "F"  # "F" or "C"

    # Confirmation verbosity
    verbosity: str = "brief"  # "brief" or "full"

    # Data retention (days)
    retention_days: int = 365

    # Email settings
    email: Optional[str] = None
    email_verified: bool = False

    # Timezone (from Alexa device or fallback)
    timezone: str = "America/New_York"

    # Setup state
    setup_complete: bool = False

    # Timestamp
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)

    @property
    def pk(self) -> str:
        """Partition key for DynamoDB."""
        return f"HOUSEHOLD#{self.household_id}"

    @property
    def sk(self) -> str:
        """Sort key for DynamoDB."""
        return "CONFIG"

    def to_dynamodb(self) -> dict[str, Any]:
        """Convert to DynamoDB item."""
        item = {
            "pk": self.pk,
            "sk": self.sk,
            "householdId": self.household_id,
            "temperatureUnit": self.temperature_unit,
            "verbosity": self.verbosity,
            "retentionDays": self.retention_days,
            "timezone": self.timezone,
            "setupComplete": self.setup_complete,
            "createdAt": self.created_at.isoformat(),
            "updatedAt": datetime.now(timezone.utc).isoformat(),
        }

        if self.primary_person_id:
            item["primaryPersonId"] = self.primary_person_id

        if self.email:
            item["email"] = self.email
            item["emailVerified"] = self.email_verified

        return item

    @classmethod
    def from_dynamodb(cls, item: dict[str, Any]) -> "HouseholdConfig":
        """Create from DynamoDB item."""
        household_id = item["pk"].replace("HOUSEHOLD#", "")

        return cls(
            household_id=household_id,
            primary_person_id=item.get("primaryPersonId"),
            temperature_unit=item.get("temperatureUnit", "F"),
            verbosity=item.get("verbosity", "brief"),
            retention_days=item.get("retentionDays", 365),
            email=item.get("email"),
            email_verified=item.get("emailVerified", False),
            timezone=item.get("timezone", "America/New_York"),
            setup_complete=item.get("setupComplete", False),
            created_at=datetime.fromisoformat(item["createdAt"])
            if "createdAt" in item
            else datetime.now(timezone.utc),
            updated_at=datetime.fromisoformat(item["updatedAt"])
            if "updatedAt" in item
            else datetime.now(timezone.utc),
        )

    @classmethod
    def new(cls, household_id: str) -> "HouseholdConfig":
        """Create a new default configuration."""
        return cls(household_id=household_id)
