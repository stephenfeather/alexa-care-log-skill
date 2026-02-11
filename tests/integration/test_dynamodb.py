"""Integration tests for DynamoDB service."""

import pytest
from datetime import datetime, timedelta, timezone
from moto import mock_aws

from services.dynamodb import DynamoDBService
from models.entry import Entry, EntryType, VitalData, VitalType, TimePrecision
from models.person import Person
from models.config import HouseholdConfig, EmailVerification


@mock_aws
class TestDynamoDBServiceConfig:
    """Tests for config operations."""

    def test_get_or_create_config_creates_new(self, dynamodb_resource):
        """Should create new config if none exists."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        config = service.get_or_create_config("household-123")

        assert config is not None
        assert config.household_id == "household-123"
        assert config.setup_complete is False

    def test_save_and_get_config(self, dynamodb_resource):
        """Should save and retrieve config."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        config = HouseholdConfig(
            household_id="household-456",
            email="test@example.com",
            email_verified=True,
            setup_complete=True,
        )
        service.save_config(config)

        retrieved = service.get_config("household-456")
        assert retrieved is not None
        assert retrieved.email == "test@example.com"
        assert retrieved.email_verified is True


@mock_aws
class TestDynamoDBServicePerson:
    """Tests for person operations."""

    def test_add_and_get_person_by_name(self, dynamodb_resource):
        """Should add and retrieve person by name."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        person = Person(name="Mom", aliases=["Mother"])
        service.add_person("household-123", person)

        retrieved = service.get_person_by_name("household-123", "Mom")
        assert retrieved is not None
        assert retrieved.name == "Mom"
        assert "Mother" in retrieved.aliases

    def test_get_person_by_alias(self, dynamodb_resource):
        """Should retrieve person by alias."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        person = Person(name="Mom", aliases=["Mother", "Mary"])
        service.add_person("household-123", person)

        retrieved = service.get_person_by_name("household-123", "Mother")
        assert retrieved is not None
        assert retrieved.name == "Mom"

    def test_get_all_persons(self, dynamodb_resource):
        """Should retrieve all persons in household."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        service.add_person("household-123", Person(name="Mom"))
        service.add_person("household-123", Person(name="Dad"))

        persons = service.get_all_persons("household-123")
        assert len(persons) == 2
        names = [p.name for p in persons]
        assert "Mom" in names
        assert "Dad" in names

    def test_delete_person(self, dynamodb_resource):
        """Should delete person."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        person = Person(name="Mom")
        service.add_person("household-123", person)

        service.delete_person("household-123", person.person_id)

        retrieved = service.get_person_by_id("household-123", person.person_id)
        assert retrieved is None


@mock_aws
class TestDynamoDBServiceEntry:
    """Tests for entry operations."""

    def test_save_and_get_last_entry(self, dynamodb_resource):
        """Should save and retrieve last entry."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        entry = Entry(
            household_id="household-123",
            person_id="person-456",
            person_name="Mom",
            entry_type=EntryType.VITAL,
            raw_utterance="120 over 80",
            parsed_timestamp=datetime.now(timezone.utc),
            vital_data=VitalData(
                vital_type=VitalType.BLOOD_PRESSURE,
                systolic=120,
                diastolic=80,
            ),
        )
        service.save_entry(entry)

        retrieved = service.get_last_entry("household-123")
        assert retrieved is not None
        assert retrieved.person_name == "Mom"
        assert retrieved.vital_data.systolic == 120

    def test_query_entries_by_time_range(self, dynamodb_resource):
        """Should query entries within time range."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        now = datetime.now(timezone.utc)

        # Create entries at different times
        for i in range(3):
            entry = Entry(
                household_id="household-123",
                person_id="person-456",
                person_name="Mom",
                entry_type=EntryType.VITAL,
                raw_utterance=f"Entry {i}",
                parsed_timestamp=now - timedelta(days=i),
            )
            service.save_entry(entry)

        # Query last 2 days
        entries = service.query_entries(
            "household-123",
            start_time=now - timedelta(days=1, hours=12),
            end_time=now + timedelta(hours=1),
        )

        assert len(entries) >= 1

    def test_delete_entry(self, dynamodb_resource):
        """Should delete entry by sort key."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        entry = Entry(
            household_id="household-123",
            person_id="person-456",
            person_name="Mom",
            entry_type=EntryType.SYMPTOM,
            raw_utterance="headache",
            parsed_timestamp=datetime.now(timezone.utc),
            symptom_text="headache",
        )
        service.save_entry(entry)

        # Get the entry to get its sk
        retrieved = service.get_last_entry("household-123")
        assert retrieved is not None

        # Delete it
        service.delete_entry("household-123", retrieved.sk)

        # Verify deleted
        after_delete = service.get_last_entry("household-123")
        assert after_delete is None


@mock_aws
class TestDynamoDBServiceEmailVerification:
    """Tests for email verification operations."""

    def test_save_and_get_verification(self, dynamodb_resource):
        """Should save and retrieve verification."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        verification = EmailVerification(
            pending_email="test@example.com",
            verification_code="123456",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        service.save_email_verification("household-123", verification)

        retrieved = service.get_email_verification("household-123")
        assert retrieved is not None
        assert retrieved.pending_email == "test@example.com"
        assert retrieved.verification_code == "123456"

    def test_delete_verification(self, dynamodb_resource):
        """Should delete verification."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        verification = EmailVerification(
            pending_email="test@example.com",
            verification_code="123456",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        service.save_email_verification("household-123", verification)
        service.delete_email_verification("household-123")

        retrieved = service.get_email_verification("household-123")
        assert retrieved is None


@mock_aws
class TestDynamoDBServiceDeleteAll:
    """Tests for delete all data operation."""

    def test_delete_all_data(self, dynamodb_resource):
        """Should delete all data for household."""
        service = DynamoDBService(
            entries_table="CareLog-Entries-test",
            config_table="CareLog-Config-test",
            dynamodb_resource=dynamodb_resource,
        )

        # Create config
        config = HouseholdConfig(household_id="household-123")
        service.save_config(config)

        # Create person
        person = Person(name="Mom")
        service.add_person("household-123", person)

        # Create entries
        for i in range(3):
            entry = Entry(
                household_id="household-123",
                person_id=person.person_id,
                person_name="Mom",
                entry_type=EntryType.SYMPTOM,
                raw_utterance=f"Entry {i}",
                parsed_timestamp=datetime.now(timezone.utc),
            )
            service.save_entry(entry)

        # Delete all
        deleted = service.delete_all_data("household-123")

        assert deleted["entries"] == 3
        assert deleted["persons"] == 1
        assert deleted["config"] == 1

        # Verify everything is gone
        assert service.get_config("household-123") is None
        assert service.get_all_persons("household-123") == []
        assert service.get_all_entries("household-123") == []
