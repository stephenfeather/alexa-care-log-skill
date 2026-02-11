"""Pytest fixtures for Care Log tests."""

import os
import sys
import pytest
import boto3
from moto import mock_aws
from datetime import datetime, timezone

# Add src/ to path so imports work like they do in Lambda
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

# Set test environment variables
os.environ["AWS_DEFAULT_REGION"] = "us-east-1"
os.environ["ENTRIES_TABLE"] = "CareLog-Entries-test"
os.environ["CONFIG_TABLE"] = "CareLog-Config-test"
os.environ["REPORTS_BUCKET"] = "care-log-reports-test"
os.environ["SES_FROM_EMAIL"] = "test@example.com"
os.environ["ENVIRONMENT"] = "test"


@pytest.fixture
def aws_credentials():
    """Mock AWS credentials for moto."""
    os.environ["AWS_ACCESS_KEY_ID"] = "testing"
    os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"
    os.environ["AWS_SECURITY_TOKEN"] = "testing"
    os.environ["AWS_SESSION_TOKEN"] = "testing"


@pytest.fixture
def dynamodb_resource(aws_credentials):
    """Create mock DynamoDB tables."""
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name="us-east-1")

        # Create entries table
        dynamodb.create_table(
            TableName="CareLog-Entries-test",
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
                {"AttributeName": "personId", "AttributeType": "S"},
                {"AttributeName": "parsedTimestamp", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "PersonTimeIndex",
                    "KeySchema": [
                        {"AttributeName": "personId", "KeyType": "HASH"},
                        {"AttributeName": "parsedTimestamp", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        # Create config table
        dynamodb.create_table(
            TableName="CareLog-Config-test",
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )

        yield dynamodb


@pytest.fixture
def s3_client(aws_credentials):
    """Create mock S3 bucket."""
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket="care-log-reports-test")
        yield s3


@pytest.fixture
def ses_client(aws_credentials):
    """Create mock SES client."""
    with mock_aws():
        ses = boto3.client("ses", region_name="us-east-1")
        # Verify email identity for testing
        ses.verify_email_identity(EmailAddress="test@example.com")
        yield ses


@pytest.fixture
def sample_household_id():
    """Sample household ID for testing."""
    return "abc123def456"


@pytest.fixture
def sample_person():
    """Sample person for testing."""
    from src.models.person import Person
    return Person(
        name="Mom",
        person_id="person-123",
        aliases=["Mother", "Mary"],
    )


@pytest.fixture
def sample_config(sample_household_id):
    """Sample household config for testing."""
    from src.models.config import HouseholdConfig
    return HouseholdConfig(
        household_id=sample_household_id,
        primary_person_id="person-123",
        temperature_unit="F",
        verbosity="brief",
        retention_days=365,
        email="test@example.com",
        email_verified=True,
        timezone="America/New_York",
        setup_complete=True,
    )


@pytest.fixture
def sample_entry(sample_household_id, sample_person):
    """Sample entry for testing."""
    from src.models.entry import Entry, EntryType, VitalData, VitalType, TimePrecision

    return Entry(
        household_id=sample_household_id,
        person_id=sample_person.person_id,
        person_name=sample_person.name,
        entry_type=EntryType.VITAL,
        raw_utterance="120 over 80 pulse 72",
        parsed_timestamp=datetime.now(timezone.utc),
        time_precision=TimePrecision.EXACT,
        vital_data=VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=120,
            diastolic=80,
            heart_rate=72,
        ),
    )
