"""Correction intent handlers for deleting and modifying entries."""

import logging

from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils import is_intent_name
from ask_sdk_model import Response

from ..services.dynamodb import DynamoDBService
from ..utils.responses import ResponseBuilder

logger = logging.getLogger(__name__)


class DeleteLastEntryIntentHandler(AbstractRequestHandler):
    """Handle DeleteLastEntryIntent - requests confirmation before delete."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("DeleteLastEntryIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        household_id = session_attr.get("household_id")
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        # Get current person context (delete last entry for current person)
        current_person_id = session_attr.get("current_person_id")

        db = DynamoDBService()
        entry = db.get_last_entry(household_id, person_id=current_person_id)

        if not entry:
            return (
                handler_input.response_builder
                .speak("There's no recent entry to delete.")
                .ask("What would you like to do?")
                .response
            )

        # Store for confirmation
        session_attr["pending_action"] = "delete_entry"
        session_attr["pending_delete_sk"] = entry.sk
        session_attr["pending_delete_info"] = {
            "entry_type": entry.entry_type.value,
            "person_name": entry.person_name,
        }

        # Ask for confirmation
        speak_output = response_builder.delete_confirmation(
            entry.entry_type.value.lower(),
            entry.person_name,
        )

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Yes or no?")
            .response
        )


def execute_delete_entry(handler_input: HandlerInput) -> Response:
    """Execute the entry deletion after confirmation."""
    session_attr = handler_input.attributes_manager.session_attributes
    household_id = session_attr.get("household_id")
    response_builder = ResponseBuilder()

    sk = session_attr.get("pending_delete_sk")
    if not sk:
        return (
            handler_input.response_builder
            .speak("I'm not sure what to delete. Say 'delete last entry' to try again.")
            .ask("What would you like to do?")
            .response
        )

    try:
        db = DynamoDBService()
        db.delete_entry(household_id, sk)

        # Clean up
        session_attr.pop("pending_action", None)
        session_attr.pop("pending_delete_sk", None)
        session_attr.pop("pending_delete_info", None)

        speak_output = response_builder.deleted()
    except Exception as e:
        logger.error(f"Failed to delete entry: {e}")
        speak_output = "I couldn't delete that entry. Please try again."

    return (
        handler_input.response_builder
        .speak(speak_output)
        .ask("What else would you like to do?")
        .response
    )


class ModifyLastEntryIntentHandler(AbstractRequestHandler):
    """Handle ModifyLastEntryIntent - update the most recent entry."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("ModifyLastEntryIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        household_id = session_attr.get("household_id")
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        new_value_slot = slots.get("newValue")
        if not new_value_slot or not new_value_slot.value:
            return (
                handler_input.response_builder
                .speak("What should the correct value be?")
                .ask("What's the correct value?")
                .response
            )

        new_value = int(new_value_slot.value)

        # Get current person context
        current_person_id = session_attr.get("current_person_id")

        db = DynamoDBService()
        entry = db.get_last_entry(household_id, person_id=current_person_id)

        if not entry:
            return (
                handler_input.response_builder
                .speak("There's no recent entry to modify.")
                .ask("What would you like to do?")
                .response
            )

        # Modify based on entry type
        modified = False

        if entry.vital_data:
            vd = entry.vital_data
            # Try to figure out what to modify based on value magnitude
            if vd.systolic is not None:
                # Blood pressure - guess based on value range
                if new_value > 100:
                    vd.systolic = new_value
                    modified = True
                elif new_value < 100:
                    vd.diastolic = new_value
                    modified = True
            elif vd.temperature is not None:
                vd.temperature = float(new_value)
                modified = True
            elif vd.spo2 is not None:
                vd.spo2 = new_value
                modified = True
            elif vd.heart_rate is not None:
                vd.heart_rate = new_value
                modified = True

        if not modified:
            return (
                handler_input.response_builder
                .speak("I'm not sure how to modify that entry. You can delete it and log a new one.")
                .ask("What would you like to do?")
                .response
            )

        # Save updated entry
        try:
            db.save_entry(entry)
            speak_output = f"Updated to {new_value}."
        except Exception as e:
            logger.error(f"Failed to modify entry: {e}")
            speak_output = "I couldn't update that entry. Please try again."

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )
