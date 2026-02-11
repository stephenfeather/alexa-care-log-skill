"""Privacy intent handlers for GDPR/CCPA compliance."""

import logging

from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils import is_intent_name
from ask_sdk_model import Response

from services.dynamodb import DynamoDBService
from services.report import ReportService
from services.email import EmailService
from utils.responses import ResponseBuilder

logger = logging.getLogger(__name__)


class DeleteAllDataIntentHandler(AbstractRequestHandler):
    """Handle DeleteAllDataIntent - requires confirmation."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("DeleteAllDataIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes

        # Set up confirmation
        session_attr["pending_action"] = "delete_all_data"

        speak_output = (
            "This will permanently delete all entries, settings, and household data. "
            "This cannot be undone. Are you sure?"
        )

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Say yes to confirm deletion, or no to cancel.")
            .response
        )


def execute_delete_all_data(handler_input: HandlerInput) -> Response:
    """Execute complete data deletion after confirmation."""
    session_attr = handler_input.attributes_manager.session_attributes
    household_id = session_attr.get("household_id")

    try:
        db = DynamoDBService()
        deleted = db.delete_all_data(household_id)

        # Clear session
        session_attr.clear()

        logger.info(
            f"Deleted all data for household: "
            f"{deleted['entries']} entries, {deleted['persons']} persons"
        )

        speak_output = "All your Care Log data has been deleted."

        return (
            handler_input.response_builder
            .speak(speak_output)
            .set_should_end_session(True)
            .response
        )

    except Exception as e:
        logger.error(f"Failed to delete all data: {e}")
        session_attr.pop("pending_action", None)

        return (
            handler_input.response_builder
            .speak("I couldn't delete the data. Please try again later.")
            .ask("What would you like to do?")
            .response
        )


class DeletePersonDataIntentHandler(AbstractRequestHandler):
    """Handle DeletePersonDataIntent - delete data for one person."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("DeletePersonDataIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        household_id = session_attr.get("household_id")

        person_slot = slots.get("person")
        if not person_slot or not person_slot.value:
            return (
                handler_input.response_builder
                .speak("Whose data should I delete?")
                .ask("Which person?")
                .response
            )

        person_name = person_slot.value.strip()
        # Strip possessive suffix if present
        if person_name.lower().endswith("'s"):
            person_name = person_name[:-2]
        elif person_name.lower().endswith("'s"):  # curly apostrophe
            person_name = person_name[:-2]

        # Find person
        db = DynamoDBService()
        person = db.get_person_by_name(household_id, person_name)

        if not person:
            response_builder = ResponseBuilder()
            speak_output = response_builder.error_person_not_found(person_name)
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask("Whose data should I delete?")
                .response
            )

        # Set up confirmation
        session_attr["pending_action"] = "delete_person_data"
        session_attr["pending_delete_person"] = {
            "person_id": person.person_id,
            "person_name": person.name,
        }

        speak_output = (
            f"This will delete all entries for {person.name} and remove them "
            "from your household. Are you sure?"
        )

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Yes or no?")
            .response
        )


def execute_delete_person_data(handler_input: HandlerInput) -> Response:
    """Execute person data deletion after confirmation."""
    session_attr = handler_input.attributes_manager.session_attributes
    household_id = session_attr.get("household_id")
    pending = session_attr.get("pending_delete_person", {})

    person_id = pending.get("person_id")
    person_name = pending.get("person_name")

    if not person_id:
        return (
            handler_input.response_builder
            .speak("I'm not sure who to delete. Please try again.")
            .ask("What would you like to do?")
            .response
        )

    try:
        db = DynamoDBService()

        # Delete entries
        deleted_count = db.delete_entries_for_person(household_id, person_id)

        # Delete person
        db.delete_person(household_id, person_id)

        # Update session
        persons = session_attr.get("persons", {})
        persons.pop(person_id, None)

        # Clear primary if this was primary
        config = session_attr.get("config", {})
        if config.get("primary_person_id") == person_id:
            config["primary_person_id"] = None
            session_attr["config_dirty"] = True

        # Clear current person if this was current
        if session_attr.get("current_person_id") == person_id:
            session_attr.pop("current_person_id", None)

        # Clean up pending state
        session_attr.pop("pending_action", None)
        session_attr.pop("pending_delete_person", None)

        logger.info(f"Deleted {deleted_count} entries for person {person_name}")

        speak_output = f"Deleted all data for {person_name}."

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("What else would you like to do?")
            .response
        )

    except Exception as e:
        logger.error(f"Failed to delete person data: {e}")
        session_attr.pop("pending_action", None)
        session_attr.pop("pending_delete_person", None)

        return (
            handler_input.response_builder
            .speak("I couldn't delete that data. Please try again later.")
            .ask("What would you like to do?")
            .response
        )


class ExportDataIntentHandler(AbstractRequestHandler):
    """Handle ExportDataIntent - GDPR data portability."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("ExportDataIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        config = session_attr.get("config", {})
        household_id = session_attr.get("household_id")
        response_builder = ResponseBuilder()

        # Check email
        email = config.get("email")
        if not email:
            speak_output = response_builder.error_no_email()
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask("What email should I send the export to?")
                .response
            )

        if not config.get("email_verified"):
            speak_output = response_builder.error_email_not_verified()
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask("What would you like to do?")
                .response
            )

        try:
            db = DynamoDBService()

            # Get all entries
            entries = db.get_all_entries(household_id)
            persons = db.get_all_persons(household_id)

            if not entries:
                return (
                    handler_input.response_builder
                    .speak("You don't have any data to export yet.")
                    .ask("What would you like to do?")
                    .response
                )

            report_service = ReportService()

            # Generate PDF report (comprehensive)
            from datetime import datetime, timedelta, timezone
            end_date = datetime.now(timezone.utc)
            # Find earliest entry
            earliest = min(entries, key=lambda e: e.parsed_timestamp)
            start_date = earliest.parsed_timestamp

            pdf_bytes = report_service.generate_report(
                entries=entries,
                persons=persons,
                start_date=start_date,
                end_date=end_date,
                household_id=household_id,
            )
            pdf_url = report_service.upload_report(pdf_bytes, household_id, "export")

            # Generate JSON export
            json_url = report_service.generate_json_export(
                entries=entries,
                persons=persons,
                household_id=household_id,
            )

            # Send email
            email_service = EmailService()
            sent = email_service.send_data_export_email(
                email=email,
                pdf_url=pdf_url,
                json_url=json_url,
                entry_count=len(entries),
            )

            if sent:
                speak_output = (
                    f"I'm sending your complete data export to {email}. "
                    f"It includes {len(entries)} entries in both PDF and JSON formats."
                )
            else:
                speak_output = "I couldn't send the export email. Please try again later."

        except Exception as e:
            logger.error(f"Data export failed: {e}")
            speak_output = "I had trouble generating your data export. Please try again later."

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )
