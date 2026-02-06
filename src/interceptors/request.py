"""Request interceptors for Care Log skill."""

import logging
from typing import Optional

from ask_sdk_core.dispatch_components import AbstractRequestInterceptor
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_model.services.service_exception import ServiceException

from ..utils.household import derive_household_id
from ..services.dynamodb import DynamoDBService

logger = logging.getLogger(__name__)


class LoggingRequestInterceptor(AbstractRequestInterceptor):
    """Log incoming requests (redacted for PHI compliance)."""

    def process(self, handler_input: HandlerInput) -> None:
        """Log request type and intent (no PHI)."""
        request = handler_input.request_envelope.request
        request_type = request.object_type

        # Log request type without PHI
        if hasattr(request, "intent"):
            intent_name = request.intent.name
            logger.info(f"Request: {request_type}, Intent: {intent_name}")
        else:
            logger.info(f"Request: {request_type}")


class LoadConfigInterceptor(AbstractRequestInterceptor):
    """Load household configuration into session attributes."""

    def process(self, handler_input: HandlerInput) -> None:
        """Load config and set up session attributes."""
        session_attr = handler_input.attributes_manager.session_attributes

        # Skip if already loaded
        if "household_id" in session_attr:
            return

        # Get Alexa user ID
        user_id = handler_input.request_envelope.context.system.user.user_id
        if not user_id:
            logger.warning("No user ID in request")
            return

        # Derive household ID
        household_id = derive_household_id(user_id)
        session_attr["household_id"] = household_id

        # Load config
        db = DynamoDBService()
        config = db.get_or_create_config(household_id)

        # Store config in session
        session_attr["config"] = {
            "primary_person_id": config.primary_person_id,
            "temperature_unit": config.temperature_unit,
            "verbosity": config.verbosity,
            "retention_days": config.retention_days,
            "email": config.email,
            "email_verified": config.email_verified,
            "timezone": config.timezone,
            "setup_complete": config.setup_complete,
        }

        # Load persons
        persons = db.get_all_persons(household_id)
        session_attr["persons"] = {
            p.person_id: {
                "person_id": p.person_id,
                "name": p.name,
                "aliases": p.aliases,
            }
            for p in persons
        }

        logger.info(f"Loaded config for household {household_id[:8]}...")


class TimezoneInterceptor(AbstractRequestInterceptor):
    """Resolve timezone from Alexa Device Settings API."""

    DEFAULT_TIMEZONE = "America/New_York"

    def process(self, handler_input: HandlerInput) -> None:
        """Get timezone from device settings."""
        session_attr = handler_input.attributes_manager.session_attributes

        # Skip if already resolved
        if "resolved_timezone" in session_attr:
            return

        try:
            # Get device ID
            device_id = (
                handler_input.request_envelope.context.system.device.device_id
            )
            if not device_id:
                raise ValueError("No device ID")

            # Get UPS client
            ups_client = (
                handler_input.service_client_factory.get_ups_service()
            )

            # Get timezone setting
            timezone = ups_client.get_system_time_zone(device_id)

            if timezone:
                session_attr["resolved_timezone"] = timezone
                logger.info(f"Resolved timezone: {timezone}")
            else:
                session_attr["resolved_timezone"] = self.DEFAULT_TIMEZONE
                logger.warning("No timezone from device, using default")

        except ServiceException as e:
            logger.warning(f"Failed to get timezone: {e}")
            session_attr["resolved_timezone"] = self.DEFAULT_TIMEZONE
        except Exception as e:
            logger.warning(f"Timezone resolution error: {e}")
            session_attr["resolved_timezone"] = self.DEFAULT_TIMEZONE
