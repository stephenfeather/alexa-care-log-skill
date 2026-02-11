"""DynamoDB service for Care Log data operations."""

import os
from datetime import datetime, timedelta, timezone
from typing import Optional
import logging

import boto3
from boto3.dynamodb.conditions import Key, Attr

from models.entry import Entry
from models.person import Person
from models.config import HouseholdConfig, EmailVerification

logger = logging.getLogger(__name__)


class DynamoDBService:
    """Service for all DynamoDB operations."""

    def __init__(
        self,
        entries_table: Optional[str] = None,
        config_table: Optional[str] = None,
        dynamodb_resource=None,
    ):
        """
        Initialize the DynamoDB service.

        Args:
            entries_table: Name of the entries table (default from env)
            config_table: Name of the config table (default from env)
            dynamodb_resource: Optional boto3 DynamoDB resource (for testing)
        """
        self.dynamodb = dynamodb_resource or boto3.resource("dynamodb")
        self.entries_table_name = entries_table or os.environ.get(
            "ENTRIES_TABLE", "CareLog-Entries-dev"
        )
        self.config_table_name = config_table or os.environ.get(
            "CONFIG_TABLE", "CareLog-Config-dev"
        )

        self._entries_table = None
        self._config_table = None

    @property
    def entries_table(self):
        """Lazy-load entries table."""
        if self._entries_table is None:
            self._entries_table = self.dynamodb.Table(self.entries_table_name)
        return self._entries_table

    @property
    def config_table(self):
        """Lazy-load config table."""
        if self._config_table is None:
            self._config_table = self.dynamodb.Table(self.config_table_name)
        return self._config_table

    # ==================== Config Operations ====================

    def get_config(self, household_id: str) -> Optional[HouseholdConfig]:
        """
        Get household configuration.

        Args:
            household_id: The household identifier

        Returns:
            HouseholdConfig if exists, None otherwise
        """
        response = self.config_table.get_item(
            Key={
                "pk": f"HOUSEHOLD#{household_id}",
                "sk": "CONFIG",
            }
        )
        item = response.get("Item")
        if item:
            return HouseholdConfig.from_dynamodb(item)
        return None

    def save_config(self, config: HouseholdConfig) -> None:
        """
        Save household configuration.

        Args:
            config: The configuration to save
        """
        self.config_table.put_item(Item=config.to_dynamodb())

    def get_or_create_config(self, household_id: str) -> HouseholdConfig:
        """
        Get existing config or create a new default one.

        Args:
            household_id: The household identifier

        Returns:
            Existing or new HouseholdConfig
        """
        config = self.get_config(household_id)
        if config is None:
            config = HouseholdConfig.new(household_id)
            self.save_config(config)
        return config

    # ==================== Person Operations ====================

    def get_person_by_id(
        self, household_id: str, person_id: str
    ) -> Optional[Person]:
        """
        Get a person by their ID.

        Args:
            household_id: The household identifier
            person_id: The person's UUID

        Returns:
            Person if found, None otherwise
        """
        response = self.config_table.get_item(
            Key={
                "pk": f"HOUSEHOLD#{household_id}",
                "sk": f"PERSON#{person_id}",
            }
        )
        item = response.get("Item")
        if item:
            return Person.from_dynamodb(item)
        return None

    def get_person_by_name(
        self, household_id: str, name: str
    ) -> Optional[Person]:
        """
        Get a person by name or alias (case-insensitive).

        Args:
            household_id: The household identifier
            name: The name or alias to search for

        Returns:
            Person if found, None otherwise
        """
        persons = self.get_all_persons(household_id)
        name_lower = name.lower().strip()

        for person in persons:
            if person.matches_name(name_lower):
                return person

        return None

    def get_all_persons(self, household_id: str) -> list[Person]:
        """
        Get all persons in a household.

        Args:
            household_id: The household identifier

        Returns:
            List of Person objects
        """
        response = self.config_table.query(
            KeyConditionExpression=Key("pk").eq(f"HOUSEHOLD#{household_id}")
            & Key("sk").begins_with("PERSON#")
        )

        return [Person.from_dynamodb(item) for item in response.get("Items", [])]

    def add_person(self, household_id: str, person: Person) -> None:
        """
        Add a person to a household.

        Args:
            household_id: The household identifier
            person: The person to add
        """
        self.config_table.put_item(Item=person.to_dynamodb(household_id))

    def update_person(self, household_id: str, person: Person) -> None:
        """
        Update an existing person.

        Args:
            household_id: The household identifier
            person: The person with updated data
        """
        self.config_table.put_item(Item=person.to_dynamodb(household_id))

    def delete_person(self, household_id: str, person_id: str) -> None:
        """
        Delete a person from a household.

        Args:
            household_id: The household identifier
            person_id: The person's UUID
        """
        self.config_table.delete_item(
            Key={
                "pk": f"HOUSEHOLD#{household_id}",
                "sk": f"PERSON#{person_id}",
            }
        )

    # ==================== Entry Operations ====================

    def save_entry(self, entry: Entry) -> None:
        """
        Save a log entry.

        Args:
            entry: The entry to save
        """
        self.entries_table.put_item(Item=entry.to_dynamodb())

    def get_last_entry(
        self,
        household_id: str,
        person_id: Optional[str] = None,
    ) -> Optional[Entry]:
        """
        Get the most recent entry.

        Args:
            household_id: The household identifier
            person_id: Optional person ID to filter by

        Returns:
            Most recent Entry if exists, None otherwise
        """
        if person_id:
            # Use GSI for person-specific query
            response = self.entries_table.query(
                IndexName="PersonTimeIndex",
                KeyConditionExpression=Key("personId").eq(person_id),
                ScanIndexForward=False,  # Descending order
                Limit=1,
            )
        else:
            # Query all entries for household
            response = self.entries_table.query(
                KeyConditionExpression=Key("pk").eq(f"HOUSEHOLD#{household_id}")
                & Key("sk").begins_with("ENTRY#"),
                ScanIndexForward=False,
                Limit=1,
            )

        items = response.get("Items", [])
        if items:
            return Entry.from_dynamodb(items[0])
        return None

    def delete_entry(self, household_id: str, sk: str) -> None:
        """
        Delete an entry by its sort key.

        Args:
            household_id: The household identifier
            sk: The entry's sort key
        """
        self.entries_table.delete_item(
            Key={
                "pk": f"HOUSEHOLD#{household_id}",
                "sk": sk,
            }
        )

    def query_entries(
        self,
        household_id: str,
        person_id: Optional[str] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> list[Entry]:
        """
        Query entries with optional filters.

        Args:
            household_id: The household identifier
            person_id: Optional person ID to filter by
            start_time: Optional start of time range
            end_time: Optional end of time range

        Returns:
            List of matching entries
        """
        if person_id:
            # Use GSI for person-specific query
            key_condition = Key("personId").eq(person_id)

            if start_time and end_time:
                key_condition = key_condition & Key("parsedTimestamp").between(
                    start_time.isoformat(), end_time.isoformat()
                )
            elif start_time:
                key_condition = key_condition & Key("parsedTimestamp").gte(
                    start_time.isoformat()
                )
            elif end_time:
                key_condition = key_condition & Key("parsedTimestamp").lte(
                    end_time.isoformat()
                )

            response = self.entries_table.query(
                IndexName="PersonTimeIndex",
                KeyConditionExpression=key_condition,
            )
        else:
            # Query by household with filter
            response = self.entries_table.query(
                KeyConditionExpression=Key("pk").eq(f"HOUSEHOLD#{household_id}")
                & Key("sk").begins_with("ENTRY#"),
            )

            # Apply time filters if specified
            items = response.get("Items", [])
            if start_time or end_time:
                filtered_items = []
                for item in items:
                    ts = datetime.fromisoformat(item["parsedTimestamp"])
                    if start_time and ts < start_time:
                        continue
                    if end_time and ts > end_time:
                        continue
                    filtered_items.append(item)
                items = filtered_items
                response["Items"] = items

        return [Entry.from_dynamodb(item) for item in response.get("Items", [])]

    def get_all_entries(self, household_id: str) -> list[Entry]:
        """
        Get all entries for a household (for export).

        Args:
            household_id: The household identifier

        Returns:
            List of all entries
        """
        entries = []
        last_evaluated_key = None

        while True:
            query_params = {
                "KeyConditionExpression": Key("pk").eq(f"HOUSEHOLD#{household_id}")
                & Key("sk").begins_with("ENTRY#"),
            }

            if last_evaluated_key:
                query_params["ExclusiveStartKey"] = last_evaluated_key

            response = self.entries_table.query(**query_params)
            entries.extend(
                [Entry.from_dynamodb(item) for item in response.get("Items", [])]
            )

            last_evaluated_key = response.get("LastEvaluatedKey")
            if not last_evaluated_key:
                break

        return entries

    def delete_entries_for_person(
        self, household_id: str, person_id: str
    ) -> int:
        """
        Delete all entries for a specific person.

        Args:
            household_id: The household identifier
            person_id: The person's UUID

        Returns:
            Number of entries deleted
        """
        # Query all entries for this person
        entries = self.query_entries(household_id, person_id=person_id)

        # Delete each entry
        for entry in entries:
            self.delete_entry(household_id, entry.sk)

        return len(entries)

    def delete_all_data(self, household_id: str) -> dict[str, int]:
        """
        Delete all data for a household (GDPR/CCPA compliance).

        Args:
            household_id: The household identifier

        Returns:
            Dict with counts of deleted items
        """
        deleted = {"entries": 0, "persons": 0, "config": 0}
        pk = f"HOUSEHOLD#{household_id}"

        # Delete all entries
        entries = self.get_all_entries(household_id)
        for entry in entries:
            self.delete_entry(household_id, entry.sk)
            deleted["entries"] += 1

        # Delete all persons
        persons = self.get_all_persons(household_id)
        for person in persons:
            self.delete_person(household_id, person.person_id)
            deleted["persons"] += 1

        # Delete config
        self.config_table.delete_item(Key={"pk": pk, "sk": "CONFIG"})
        deleted["config"] = 1

        # Delete any pending email verification
        self.config_table.delete_item(Key={"pk": pk, "sk": "EMAIL_VERIFY"})

        return deleted

    # ==================== Email Verification Operations ====================

    def save_email_verification(
        self, household_id: str, verification: EmailVerification
    ) -> None:
        """
        Save email verification state.

        Args:
            household_id: The household identifier
            verification: The verification state to save
        """
        self.config_table.put_item(
            Item=verification.to_dynamodb(household_id)
        )

    def get_email_verification(
        self, household_id: str
    ) -> Optional[EmailVerification]:
        """
        Get pending email verification state.

        Args:
            household_id: The household identifier

        Returns:
            EmailVerification if exists, None otherwise
        """
        response = self.config_table.get_item(
            Key={
                "pk": f"HOUSEHOLD#{household_id}",
                "sk": "EMAIL_VERIFY",
            }
        )
        item = response.get("Item")
        if item:
            return EmailVerification.from_dynamodb(item)
        return None

    def delete_email_verification(self, household_id: str) -> None:
        """
        Delete email verification state.

        Args:
            household_id: The household identifier
        """
        self.config_table.delete_item(
            Key={
                "pk": f"HOUSEHOLD#{household_id}",
                "sk": "EMAIL_VERIFY",
            }
        )

    def increment_verification_attempts(self, household_id: str) -> int:
        """
        Increment verification attempt counter.

        Args:
            household_id: The household identifier

        Returns:
            New attempt count
        """
        response = self.config_table.update_item(
            Key={
                "pk": f"HOUSEHOLD#{household_id}",
                "sk": "EMAIL_VERIFY",
            },
            UpdateExpression="SET attempts = attempts + :inc",
            ExpressionAttributeValues={":inc": 1},
            ReturnValues="UPDATED_NEW",
        )
        return response["Attributes"]["attempts"]

    # ==================== TTL Helpers ====================

    def calculate_ttl(self, retention_days: int) -> int:
        """
        Calculate TTL timestamp for entry expiration.

        Args:
            retention_days: Number of days to retain

        Returns:
            Unix timestamp for TTL
        """
        if retention_days <= 0:
            # No TTL (unlimited retention)
            return 0

        expiry = datetime.now(timezone.utc) + timedelta(days=retention_days)
        return int(expiry.timestamp())
