"""Seizure logging intent handlers with multi-turn dialog."""

import logging
from datetime import datetime, timezone

from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils import is_intent_name
from ask_sdk_model import Response

from models.entry import Entry, EntryType, SeizureData, TimePrecision
from services.dynamodb import DynamoDBService
from services.time_parser import TimeParser
from utils.responses import ResponseBuilder
from intents.logging import get_person_from_context, save_entry_with_retry

logger = logging.getLogger(__name__)


class LogSeizureIntentHandler(AbstractRequestHandler):
    """Handle LogSeizureIntent - starts seizure logging flow."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("LogSeizureIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        person_slot = slots.get("person")
        person_name = person_slot.value if person_slot and person_slot.value else None

        # Get person
        person, error_response = get_person_from_context(handler_input, person_name)
        if error_response:
            return error_response

        # Seizures require explicit person confirmation (high-severity)
        if not person_name:
            session_attr["pending_action"] = "confirm_seizure_person"
            session_attr["pending_seizure"] = {
                "person_id": person.person_id,
                "person_name": person.name,
            }
            return (
                handler_input.response_builder
                .speak(f"I heard a seizure. Is this for {person.name}?")
                .ask(f"Is this seizure for {person.name}?")
                .response
            )

        # Person confirmed, continue to duration question
        return _ask_seizure_duration(handler_input, person)


def continue_seizure_logging(handler_input: HandlerInput) -> Response:
    """Continue seizure logging after person confirmation."""
    session_attr = handler_input.attributes_manager.session_attributes
    pending = session_attr.get("pending_seizure", {})

    person_id = pending.get("person_id")
    person_name = pending.get("person_name")

    if not person_id:
        return (
            handler_input.response_builder
            .speak("I'm not sure who had the seizure. Who was it?")
            .ask("Who had the seizure?")
            .response
        )

    # Create minimal person object for flow
    class PersonStub:
        def __init__(self, pid, name):
            self.person_id = pid
            self.name = name

    person = PersonStub(person_id, person_name)
    session_attr.pop("pending_action", None)

    return _ask_seizure_duration(handler_input, person)


def _ask_seizure_duration(handler_input: HandlerInput, person) -> Response:
    """Ask for seizure duration."""
    session_attr = handler_input.attributes_manager.session_attributes

    # Store seizure state
    session_attr["seizure_flow"] = {
        "person_id": person.person_id,
        "person_name": person.name,
        "state": "awaiting_duration",
    }

    return (
        handler_input.response_builder
        .speak("How long did it last?")
        .ask("How long was the seizure?")
        .response
    )


class SeizureDurationIntentHandler(AbstractRequestHandler):
    """Handle SeizureDurationIntent - captures seizure duration."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        if not is_intent_name("SeizureDurationIntent")(handler_input):
            return False

        session_attr = handler_input.attributes_manager.session_attributes
        seizure_flow = session_attr.get("seizure_flow", {})
        return seizure_flow.get("state") == "awaiting_duration"

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        duration_slot = slots.get("duration")
        unit_slot = slots.get("durationUnit")

        if not duration_slot or not duration_slot.value:
            return (
                handler_input.response_builder
                .speak("How long did it last?")
                .ask("How many minutes or seconds?")
                .response
            )

        duration = float(duration_slot.value)
        unit = unit_slot.value.lower() if unit_slot and unit_slot.value else "minutes"

        # Convert to minutes
        if "second" in unit:
            duration_minutes = duration / 60
        else:
            duration_minutes = duration

        # Store and ask for severity
        seizure_flow = session_attr.get("seizure_flow", {})
        seizure_flow["duration_minutes"] = duration_minutes
        seizure_flow["state"] = "awaiting_severity"

        return (
            handler_input.response_builder
            .speak("On a scale of 1 to 5, how severe?")
            .ask("Severity from 1 to 5?")
            .response
        )


class SeizureSeverityIntentHandler(AbstractRequestHandler):
    """Handle SeizureSeverityIntent - captures severity and saves entry."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        if not is_intent_name("SeizureSeverityIntent")(handler_input):
            return False

        session_attr = handler_input.attributes_manager.session_attributes
        seizure_flow = session_attr.get("seizure_flow", {})
        return seizure_flow.get("state") == "awaiting_severity"

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        severity_slot = slots.get("severity")
        if not severity_slot or not severity_slot.value:
            return (
                handler_input.response_builder
                .speak("On a scale of 1 to 5, how severe was it?")
                .ask("What severity, 1 to 5?")
                .response
            )

        severity = int(severity_slot.value)
        # Clamp to 1-5
        severity = max(1, min(5, severity))

        # Get seizure flow data
        seizure_flow = session_attr.get("seizure_flow", {})
        person_id = seizure_flow.get("person_id")
        person_name = seizure_flow.get("person_name")
        duration_minutes = seizure_flow.get("duration_minutes")

        # Create seizure data
        seizure_data = SeizureData(
            duration_minutes=duration_minutes,
            severity=severity,
        )

        # Create entry
        entry = Entry(
            household_id=session_attr.get("household_id"),
            person_id=person_id,
            person_name=person_name,
            entry_type=EntryType.SEIZURE,
            raw_utterance=f"seizure - {duration_minutes} min, severity {severity}",
            parsed_timestamp=datetime.now(timezone.utc),
            time_precision=TimePrecision.EXACT,
            seizure_data=seizure_data,
        )

        # Save entry
        saved = save_entry_with_retry(handler_input, entry)

        # Clean up flow state
        session_attr.pop("seizure_flow", None)
        session_attr.pop("pending_seizure", None)

        if saved:
            # Format duration for speech
            if duration_minutes < 1:
                duration_str = f"{int(duration_minutes * 60)} seconds"
            else:
                duration_str = f"{duration_minutes:.1f} minutes".rstrip("0").rstrip(".")
                if duration_minutes == 1:
                    duration_str = "1 minute"

            speak_output = f"Logged seizure for {person_name} - {duration_str}, severity {severity}."
        else:
            speak_output = response_builder.error_save_retry()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(response_builder.ask_anything_else())
            .response
        )
