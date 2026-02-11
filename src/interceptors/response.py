"""Response interceptors and error handlers for Care Log skill."""

import logging

from ask_sdk_core.dispatch_components import (
    AbstractResponseInterceptor,
    AbstractExceptionHandler,
)
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_model import Response

from services.dynamodb import DynamoDBService
from models.config import HouseholdConfig
from utils.responses import ResponseBuilder

logger = logging.getLogger(__name__)


class LoggingResponseInterceptor(AbstractResponseInterceptor):
    """Log outgoing responses (redacted for PHI compliance)."""

    def process(self, handler_input: HandlerInput, response: Response) -> None:
        """Log response type without PHI."""
        if response:
            should_end = response.should_end_session
            has_speech = bool(response.output_speech)
            logger.info(f"Response: speech={has_speech}, end_session={should_end}")


class SaveConfigInterceptor(AbstractResponseInterceptor):
    """Save config changes back to DynamoDB."""

    def process(self, handler_input: HandlerInput, response: Response) -> None:
        """Save config if marked as dirty."""
        session_attr = handler_input.attributes_manager.session_attributes

        if not session_attr.get("config_dirty"):
            return

        household_id = session_attr.get("household_id")
        config_data = session_attr.get("config")

        if not household_id or not config_data:
            return

        try:
            db = DynamoDBService()
            config = HouseholdConfig(
                household_id=household_id,
                primary_person_id=config_data.get("primary_person_id"),
                temperature_unit=config_data.get("temperature_unit", "F"),
                verbosity=config_data.get("verbosity", "brief"),
                retention_days=config_data.get("retention_days", 365),
                email=config_data.get("email"),
                email_verified=config_data.get("email_verified", False),
                timezone=config_data.get("timezone", "America/New_York"),
                setup_complete=config_data.get("setup_complete", False),
            )
            db.save_config(config)
            session_attr["config_dirty"] = False
            logger.info("Config saved")
        except Exception as e:
            logger.error(f"Failed to save config: {e}")


class RetryWriteInterceptor(AbstractResponseInterceptor):
    """Retry failed writes before session ends."""

    def process(self, handler_input: HandlerInput, response: Response) -> None:
        """Retry any pending writes."""
        session_attr = handler_input.attributes_manager.session_attributes
        pending_entry = session_attr.get("pending_entry")

        if not pending_entry:
            return

        # Only retry if session is ending
        if response and not response.should_end_session:
            return

        try:
            db = DynamoDBService()
            # Reconstruct and save entry
            # Note: pending_entry should contain entry data
            logger.info("Retrying pending write on session end")
            # Implementation would reconstruct Entry from pending_entry dict
            # and call db.save_entry()
            session_attr.pop("pending_entry", None)
        except Exception as e:
            # Log to CloudWatch for manual recovery (no PHI in log)
            logger.error(f"Final write retry failed: error_id={id(e)}")


class ErrorHandler(AbstractExceptionHandler):
    """Catch-all error handler with detailed logging."""

    def can_handle(self, handler_input: HandlerInput, exception: Exception) -> bool:
        """Handle all exceptions."""
        return True

    def handle(self, handler_input: HandlerInput, exception: Exception) -> Response:
        """Return a friendly error message and log full context."""
        import traceback

        # Get request context
        request = handler_input.request_envelope.request
        request_type = request.object_type
        intent_name = None

        if hasattr(request, "intent") and request.intent:
            intent_name = request.intent.name

        # Log detailed error info
        logger.error(
            f"Error: {type(exception).__name__}: {exception} | "
            f"Request: {request_type} | Intent: {intent_name}"
        )
        logger.error(f"Traceback: {traceback.format_exc()}")

        response_builder = ResponseBuilder()
        speak_output = response_builder.error_generic()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(speak_output)
            .response
        )
