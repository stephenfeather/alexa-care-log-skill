"""Logging intent handlers for vitals, activities, and symptoms."""

import logging
from datetime import datetime, timezone

from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils import is_intent_name
from ask_sdk_model import Response

from models.entry import Entry, EntryType, VitalData, VitalType, ActivityType, TimePrecision
from models.person import Person
from services.dynamodb import DynamoDBService
from services.time_parser import TimeParser
from utils.thresholds import check_thresholds
from utils.keywords import extract_keywords
from utils.responses import ResponseBuilder

logger = logging.getLogger(__name__)


def get_person_from_context(handler_input: HandlerInput, person_name: str = None) -> tuple:
    """
    Get person from slot or session context.

    Returns:
        Tuple of (Person, error_response) - error_response is None if person found
    """
    session_attr = handler_input.attributes_manager.session_attributes
    household_id = session_attr.get("household_id")
    config = session_attr.get("config", {})
    response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

    db = DynamoDBService()

    if person_name:
        # Strip possessive suffix if present
        if person_name.lower().endswith("'s"):
            person_name = person_name[:-2]
        elif person_name.lower().endswith("'s"):  # curly apostrophe
            person_name = person_name[:-2]
        person = db.get_person_by_name(household_id, person_name)
        if person:
            # Update context
            session_attr["current_person_id"] = person.person_id
            return person, None
        else:
            error = response_builder.error_person_not_found(person_name)
            return None, (
                handler_input.response_builder
                .speak(error)
                .ask("Who is this for?")
                .response
            )

    # Check session context
    current_person_id = session_attr.get("current_person_id")
    if current_person_id:
        person = db.get_person_by_id(household_id, current_person_id)
        if person:
            return person, None

    # Fall back to primary person
    primary_id = config.get("primary_person_id")
    if primary_id:
        person = db.get_person_by_id(household_id, primary_id)
        if person:
            session_attr["current_person_id"] = person.person_id
            return person, None

    # No person context
    error = response_builder.error_no_person()
    return None, (
        handler_input.response_builder
        .speak(error)
        .ask("Who is this for?")
        .response
    )


def save_entry_with_retry(handler_input: HandlerInput, entry: Entry) -> bool:
    """Save entry with retry logic."""
    session_attr = handler_input.attributes_manager.session_attributes

    try:
        db = DynamoDBService()

        # Calculate TTL
        config = session_attr.get("config", {})
        retention_days = config.get("retention_days", 365)
        if retention_days > 0:
            entry.ttl = db.calculate_ttl(retention_days)

        db.save_entry(entry)
        return True
    except Exception as e:
        logger.error(f"Failed to save entry: {e}")
        # Store for retry
        session_attr["pending_entry"] = entry.to_dynamodb()
        return False


class LogBloodPressureIntentHandler(AbstractRequestHandler):
    """Handle LogBloodPressureIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("LogBloodPressureIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        # Get values
        systolic_slot = slots.get("systolic")
        diastolic_slot = slots.get("diastolic")
        pulse_slot = slots.get("pulse")
        person_slot = slots.get("person")

        if not systolic_slot or not systolic_slot.value or not diastolic_slot or not diastolic_slot.value:
            return (
                handler_input.response_builder
                .speak("What is the blood pressure? Say the systolic over diastolic.")
                .ask("What's the blood pressure?")
                .response
            )

        systolic = int(systolic_slot.value)
        diastolic = int(diastolic_slot.value)
        pulse = int(pulse_slot.value) if pulse_slot and pulse_slot.value else None

        # Get person
        person_name = person_slot.value if person_slot and person_slot.value else None
        person, error_response = get_person_from_context(handler_input, person_name)
        if error_response:
            return error_response

        # Parse time
        timezone = session_attr.get("resolved_timezone", "America/New_York")
        time_parser = TimeParser(timezone)
        time_slot = slots.get("timeExpression")
        time_phrase = time_slot.value if time_slot and time_slot.value else ""
        parsed_time = time_parser.parse(time_phrase)

        # Create vital data
        vital_data = VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=systolic,
            diastolic=diastolic,
            heart_rate=pulse,
        )

        # Check thresholds
        warnings = check_thresholds(vital_data, person, config.get("temperature_unit", "F"))

        # Build raw utterance for storage
        raw = f"{systolic} over {diastolic}"
        if pulse:
            raw += f" pulse {pulse}"

        # Create entry
        entry = Entry(
            household_id=session_attr.get("household_id"),
            person_id=person.person_id,
            person_name=person.name,
            entry_type=EntryType.VITAL,
            raw_utterance=raw,
            parsed_timestamp=parsed_time.timestamp,
            time_precision=parsed_time.precision,
            vital_data=vital_data,
        )

        # Save
        saved = save_entry_with_retry(handler_input, entry)

        if saved:
            speak_output = response_builder.logged_confirmation(
                "blood pressure", person.name, vital_data, warnings
            )
        else:
            speak_output = response_builder.error_save_retry()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(response_builder.ask_anything_else())
            .response
        )


class LogTemperatureIntentHandler(AbstractRequestHandler):
    """Handle LogTemperatureIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("LogTemperatureIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        temp_slot = slots.get("temperature")
        person_slot = slots.get("person")

        if not temp_slot or not temp_slot.value:
            return (
                handler_input.response_builder
                .speak("What is the temperature?")
                .ask("What's the temperature?")
                .response
            )

        temperature = float(temp_slot.value)
        temp_unit = config.get("temperature_unit", "F")

        # Get person
        person_name = person_slot.value if person_slot and person_slot.value else None
        person, error_response = get_person_from_context(handler_input, person_name)
        if error_response:
            return error_response

        # Parse time
        timezone = session_attr.get("resolved_timezone", "America/New_York")
        time_parser = TimeParser(timezone)
        time_slot = slots.get("timeExpression")
        time_phrase = time_slot.value if time_slot and time_slot.value else ""
        parsed_time = time_parser.parse(time_phrase)

        # Create vital data
        vital_data = VitalData(
            vital_type=VitalType.TEMPERATURE,
            temperature=temperature,
            temperature_unit=temp_unit,
        )

        # Check thresholds
        warnings = check_thresholds(vital_data, person, temp_unit)

        # Create entry
        entry = Entry(
            household_id=session_attr.get("household_id"),
            person_id=person.person_id,
            person_name=person.name,
            entry_type=EntryType.VITAL,
            raw_utterance=f"temperature {temperature}",
            parsed_timestamp=parsed_time.timestamp,
            time_precision=parsed_time.precision,
            vital_data=vital_data,
        )

        saved = save_entry_with_retry(handler_input, entry)

        if saved:
            speak_output = response_builder.logged_confirmation(
                "temperature", person.name, vital_data, warnings
            )
        else:
            speak_output = response_builder.error_save_retry()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(response_builder.ask_anything_else())
            .response
        )


class LogOxygenIntentHandler(AbstractRequestHandler):
    """Handle LogOxygenIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("LogOxygenIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        spo2_slot = slots.get("oxygenLevel")
        oxygen_source_slot = slots.get("oxygenSource")
        person_slot = slots.get("person")

        if not spo2_slot or not spo2_slot.value:
            return (
                handler_input.response_builder
                .speak("What is the oxygen level?")
                .ask("What's the SpO2?")
                .response
            )

        spo2 = int(spo2_slot.value)
        oxygen_source = oxygen_source_slot.value if oxygen_source_slot and oxygen_source_slot.value else None

        # Get person
        person_name = person_slot.value if person_slot and person_slot.value else None
        person, error_response = get_person_from_context(handler_input, person_name)
        if error_response:
            return error_response

        # Parse time
        timezone = session_attr.get("resolved_timezone", "America/New_York")
        time_parser = TimeParser(timezone)
        time_slot = slots.get("timeExpression")
        time_phrase = time_slot.value if time_slot and time_slot.value else ""
        parsed_time = time_parser.parse(time_phrase)

        # Create vital data
        vital_data = VitalData(
            vital_type=VitalType.SPO2,
            spo2=spo2,
            supplemental_oxygen=oxygen_source,
        )

        # Check thresholds
        warnings = check_thresholds(vital_data, person, config.get("temperature_unit", "F"))

        # Build raw utterance
        raw = f"oxygen {spo2} percent"
        if oxygen_source:
            raw += f" on {oxygen_source}"

        # Create entry
        entry = Entry(
            household_id=session_attr.get("household_id"),
            person_id=person.person_id,
            person_name=person.name,
            entry_type=EntryType.VITAL,
            raw_utterance=raw,
            parsed_timestamp=parsed_time.timestamp,
            time_precision=parsed_time.precision,
            vital_data=vital_data,
        )

        saved = save_entry_with_retry(handler_input, entry)

        if saved:
            speak_output = response_builder.logged_confirmation(
                "oxygen", person.name, vital_data, warnings
            )
        else:
            speak_output = response_builder.error_save_retry()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(response_builder.ask_anything_else())
            .response
        )


class LogHeartRateIntentHandler(AbstractRequestHandler):
    """Handle LogHeartRateIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("LogHeartRateIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        hr_slot = slots.get("heartRate")
        person_slot = slots.get("person")

        if not hr_slot or not hr_slot.value:
            return (
                handler_input.response_builder
                .speak("What is the heart rate?")
                .ask("What's the pulse?")
                .response
            )

        heart_rate = int(hr_slot.value)

        # Get person
        person_name = person_slot.value if person_slot and person_slot.value else None
        person, error_response = get_person_from_context(handler_input, person_name)
        if error_response:
            return error_response

        # Parse time
        timezone = session_attr.get("resolved_timezone", "America/New_York")
        time_parser = TimeParser(timezone)
        time_slot = slots.get("timeExpression")
        time_phrase = time_slot.value if time_slot and time_slot.value else ""
        parsed_time = time_parser.parse(time_phrase)

        # Create vital data
        vital_data = VitalData(
            vital_type=VitalType.HEART_RATE,
            heart_rate=heart_rate,
        )

        # Check thresholds
        warnings = check_thresholds(vital_data, person, config.get("temperature_unit", "F"))

        # Create entry
        entry = Entry(
            household_id=session_attr.get("household_id"),
            person_id=person.person_id,
            person_name=person.name,
            entry_type=EntryType.VITAL,
            raw_utterance=f"heart rate {heart_rate}",
            parsed_timestamp=parsed_time.timestamp,
            time_precision=parsed_time.precision,
            vital_data=vital_data,
        )

        saved = save_entry_with_retry(handler_input, entry)

        if saved:
            speak_output = response_builder.logged_confirmation(
                "heart rate", person.name, vital_data, warnings
            )
        else:
            speak_output = response_builder.error_save_retry()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(response_builder.ask_anything_else())
            .response
        )


class LogActivityIntentHandler(AbstractRequestHandler):
    """Handle LogActivityIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("LogActivityIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        activity_slot = slots.get("activity")
        person_slot = slots.get("person")
        notes_slot = slots.get("notes")

        if not activity_slot or not activity_slot.value:
            return (
                handler_input.response_builder
                .speak("What activity should I log?")
                .ask("What happened?")
                .response
            )

        activity_value = activity_slot.value.lower()
        notes = notes_slot.value if notes_slot and notes_slot.value else None

        # Map to activity type
        activity_type = ActivityType.OTHER
        for at in ActivityType:
            if at.value in activity_value:
                activity_type = at
                break

        # Special handling for falls (high-severity)
        is_fall = activity_type == ActivityType.FALL

        # Get person
        person_name = person_slot.value if person_slot and person_slot.value else None
        person, error_response = get_person_from_context(handler_input, person_name)
        if error_response:
            return error_response

        # For falls, require confirmation if person wasn't specified
        if is_fall and not person_name:
            session_attr["pending_action"] = "confirm_fall_person"
            session_attr["pending_activity"] = activity_value
            return (
                handler_input.response_builder
                .speak(f"I heard a fall. Is this for {person.name}?")
                .ask(f"Is this fall for {person.name}?")
                .response
            )

        # Parse time
        timezone = session_attr.get("resolved_timezone", "America/New_York")
        time_parser = TimeParser(timezone)
        time_slot = slots.get("timeExpression")
        time_phrase = time_slot.value if time_slot and time_slot.value else ""
        parsed_time = time_parser.parse(time_phrase)

        # Create entry
        entry = Entry(
            household_id=session_attr.get("household_id"),
            person_id=person.person_id,
            person_name=person.name,
            entry_type=EntryType.ACTIVITY,
            raw_utterance=activity_value,
            parsed_timestamp=parsed_time.timestamp,
            time_precision=parsed_time.precision,
            activity_type=activity_type,
            activity_notes=notes,
        )

        saved = save_entry_with_retry(handler_input, entry)

        if saved:
            speak_output = response_builder.logged_confirmation("activity", person.name)
        else:
            speak_output = response_builder.error_save_retry()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(response_builder.ask_anything_else())
            .response
        )


class LogSymptomIntentHandler(AbstractRequestHandler):
    """Handle LogSymptomIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("LogSymptomIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        symptom_slot = slots.get("symptom")
        person_slot = slots.get("person")

        if not symptom_slot or not symptom_slot.value:
            return (
                handler_input.response_builder
                .speak("What symptom should I log?")
                .ask("What's the symptom?")
                .response
            )

        symptom_text = symptom_slot.value

        # Get person
        person_name = person_slot.value if person_slot and person_slot.value else None
        person, error_response = get_person_from_context(handler_input, person_name)
        if error_response:
            return error_response

        # Extract keywords
        keywords = extract_keywords(symptom_text)

        # Create entry
        entry = Entry(
            household_id=session_attr.get("household_id"),
            person_id=person.person_id,
            person_name=person.name,
            entry_type=EntryType.SYMPTOM,
            raw_utterance=symptom_text,
            parsed_timestamp=datetime.now(timezone.utc),
            time_precision=TimePrecision.EXACT,
            symptom_text=symptom_text,
            keywords=keywords,
        )

        saved = save_entry_with_retry(handler_input, entry)

        if saved:
            speak_output = response_builder.logged_confirmation("observation", person.name)
        else:
            speak_output = response_builder.error_save_retry()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(response_builder.ask_anything_else())
            .response
        )


class SetPersonContextIntentHandler(AbstractRequestHandler):
    """Handle SetPersonContextIntent to switch who we're logging for."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SetPersonContextIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        person_slot = slots.get("person")
        if not person_slot or not person_slot.value:
            return (
                handler_input.response_builder
                .speak("Who should I log for?")
                .ask("Which person?")
                .response
            )

        person_name = person_slot.value.strip()
        household_id = session_attr.get("household_id")

        db = DynamoDBService()
        person = db.get_person_by_name(household_id, person_name)

        if not person:
            speak_output = response_builder.error_person_not_found(person_name)
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask("Who should I log for?")
                .response
            )

        # Update context
        session_attr["current_person_id"] = person.person_id
        speak_output = f"Logging for {person.name}. What would you like to record?"

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("What would you like to record?")
            .response
        )
