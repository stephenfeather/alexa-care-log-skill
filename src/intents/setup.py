"""Setup and configuration intent handlers for Care Log skill."""

import logging

from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils import is_intent_name
from ask_sdk_model import Response

from models.person import Person, VitalThresholds
from services.dynamodb import DynamoDBService
from services.email import EmailService
from utils.responses import ResponseBuilder

logger = logging.getLogger(__name__)


class AddPersonIntentHandler(AbstractRequestHandler):
    """Handle AddPersonIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AddPersonIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        person_name = slots.get("personName")
        if not person_name or not person_name.value:
            return (
                handler_input.response_builder
                .speak("What is the person's name?")
                .ask("What name should I use?")
                .response
            )

        name = person_name.value.strip().title()
        household_id = session_attr.get("household_id")
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        # Check for duplicate
        db = DynamoDBService()
        existing = db.get_person_by_name(household_id, name)
        if existing:
            return (
                handler_input.response_builder
                .speak(f"{name} is already in the household. Who else would you like to add?")
                .ask("Who would you like to add?")
                .response
            )

        # Create and save person
        person = Person(name=name)
        db.add_person(household_id, person)

        # Update session
        if "persons" not in session_attr:
            session_attr["persons"] = {}
        session_attr["persons"][person.person_id] = {
            "person_id": person.person_id,
            "name": name,
            "aliases": [],
        }

        # Set as primary if first person
        if not config.get("primary_person_id"):
            config["primary_person_id"] = person.person_id
            session_attr["config_dirty"] = True

        # Check if in setup flow
        setup_state = session_attr.get("setup_state")
        if setup_state == "awaiting_person":
            session_attr["setup_state"] = "awaiting_email"
            speak_output = response_builder.setup_email_optional(name)
        else:
            speak_output = f"Added {name}. Anything else?"

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("What else would you like to do?")
            .response
        )


class AddAliasIntentHandler(AbstractRequestHandler):
    """Handle AddAliasIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AddAliasIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        person_slot = slots.get("person")
        alias_slot = slots.get("alias")

        if not person_slot or not person_slot.value:
            return (
                handler_input.response_builder
                .speak("Who do you want to add an alias for?")
                .ask("Which person?")
                .response
            )

        if not alias_slot or not alias_slot.value:
            return (
                handler_input.response_builder
                .speak("What alias should I add?")
                .ask("What other name?")
                .response
            )

        person_name = person_slot.value.strip()
        # Strip possessive suffix if present
        if person_name.lower().endswith("'s"):
            person_name = person_name[:-2]
        elif person_name.lower().endswith("'s"):  # curly apostrophe
            person_name = person_name[:-2]
        alias = alias_slot.value.strip().title()
        household_id = session_attr.get("household_id")

        db = DynamoDBService()
        person = db.get_person_by_name(household_id, person_name)

        if not person:
            response_builder = ResponseBuilder()
            speak_output = response_builder.error_person_not_found(person_name)
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask("Who would you like to add an alias for?")
                .response
            )

        # Add alias
        person.add_alias(alias)
        db.update_person(household_id, person)

        # Update session
        if person.person_id in session_attr.get("persons", {}):
            session_attr["persons"][person.person_id]["aliases"] = person.aliases

        speak_output = f"Got it. {person.name} can also be called {alias}."
        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )


class SetPrimaryPersonIntentHandler(AbstractRequestHandler):
    """Handle SetPrimaryPersonIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SetPrimaryPersonIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        person_slot = slots.get("person")
        if not person_slot or not person_slot.value:
            return (
                handler_input.response_builder
                .speak("Who should be the primary person?")
                .ask("Which person?")
                .response
            )

        person_name = person_slot.value.strip()
        # Strip possessive suffix if present
        if person_name.lower().endswith("'s"):
            person_name = person_name[:-2]
        elif person_name.lower().endswith("'s"):  # curly apostrophe
            person_name = person_name[:-2]
        household_id = session_attr.get("household_id")

        db = DynamoDBService()
        person = db.get_person_by_name(household_id, person_name)

        if not person:
            response_builder = ResponseBuilder()
            speak_output = response_builder.error_person_not_found(person_name)
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask("Who should be primary?")
                .response
            )

        # Update config
        config = session_attr.get("config", {})
        config["primary_person_id"] = person.person_id
        session_attr["config_dirty"] = True

        speak_output = f"{person.name} is now the primary person."
        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )


class SetEmailIntentHandler(AbstractRequestHandler):
    """Handle SetEmailIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SetEmailIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        response_builder = ResponseBuilder()

        email_slot = slots.get("email")
        if not email_slot or not email_slot.value:
            return (
                handler_input.response_builder
                .speak("What email address should I use?")
                .ask("What is your email?")
                .response
            )

        email = email_slot.value.strip().lower()
        # Basic validation
        if "@" not in email or "." not in email:
            return (
                handler_input.response_builder
                .speak("That doesn't look like a valid email. Please try again.")
                .ask("What is your email address?")
                .response
            )

        household_id = session_attr.get("household_id")

        # Create verification
        email_service = EmailService()
        verification = email_service.create_verification(email)

        # Save verification state
        db = DynamoDBService()
        db.save_email_verification(household_id, verification)

        # Send verification email
        sent = email_service.send_verification_email(email, verification.verification_code)

        if sent:
            session_attr["awaiting_verification"] = True
            speak_output = response_builder.verification_sent(email)
        else:
            speak_output = "I couldn't send the verification email. Please try again later."

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Tell me the code when you receive it.")
            .response
        )


class VerifyEmailIntentHandler(AbstractRequestHandler):
    """Handle VerifyEmailIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("VerifyEmailIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        response_builder = ResponseBuilder()

        code_slot = slots.get("code")
        if not code_slot or not code_slot.value:
            return (
                handler_input.response_builder
                .speak("What is the verification code?")
                .ask("Tell me the 6-digit code.")
                .response
            )

        # Extract digits from code
        provided_code = "".join(c for c in code_slot.value if c.isdigit())
        household_id = session_attr.get("household_id")

        db = DynamoDBService()
        email_service = EmailService()

        # Get verification record
        verification = db.get_email_verification(household_id)
        if not verification:
            return (
                handler_input.response_builder
                .speak("I don't have a pending verification. Say 'set my email' to start.")
                .ask("What would you like to do?")
                .response
            )

        # Verify code
        success, error = email_service.verify_code(verification, provided_code)

        if success:
            # Update config with verified email
            config = session_attr.get("config", {})
            config["email"] = verification.pending_email
            config["email_verified"] = True
            session_attr["config_dirty"] = True

            # Clean up verification record
            db.delete_email_verification(household_id)
            session_attr.pop("awaiting_verification", None)

            # Check if completing setup
            setup_state = session_attr.get("setup_state")
            if setup_state == "awaiting_email":
                config["setup_complete"] = True
                session_attr.pop("setup_state", None)
                speak_output = response_builder.setup_complete()
            else:
                speak_output = response_builder.email_verified(verification.pending_email)
        else:
            # Increment attempts
            db.increment_verification_attempts(household_id)

            if error == "expired":
                speak_output = response_builder.verification_expired()
            elif error == "rate_limited":
                speak_output = "Too many attempts. Please wait a few minutes and try again."
            else:
                speak_output = response_builder.verification_failed()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("What else would you like to do?")
            .response
        )


class ResendVerificationIntentHandler(AbstractRequestHandler):
    """Handle ResendVerificationIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("ResendVerificationIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        household_id = session_attr.get("household_id")
        response_builder = ResponseBuilder()

        db = DynamoDBService()
        verification = db.get_email_verification(household_id)

        if not verification:
            return (
                handler_input.response_builder
                .speak("I don't have a pending verification. Say 'set my email' to start.")
                .ask("What would you like to do?")
                .response
            )

        # Create new verification
        email_service = EmailService()
        new_verification = email_service.create_verification(verification.pending_email)
        db.save_email_verification(household_id, new_verification)

        # Send email
        sent = email_service.send_verification_email(
            verification.pending_email, new_verification.verification_code
        )

        if sent:
            speak_output = f"I've sent a new code to {verification.pending_email}."
        else:
            speak_output = "I couldn't send the email. Please try again later."

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Tell me the code when you receive it.")
            .response
        )


class SetThresholdIntentHandler(AbstractRequestHandler):
    """Handle SetThresholdIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SetThresholdIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        person_slot = slots.get("person")
        vital_type_slot = slots.get("vitalType")
        threshold_slot = slots.get("threshold")
        value_slot = slots.get("value")
        value2_slot = slots.get("maxValue")

        if not person_slot or not person_slot.value:
            return (
                handler_input.response_builder
                .speak("Whose threshold should I set?")
                .ask("Which person?")
                .response
            )

        person_name = person_slot.value.strip()
        # Strip possessive suffix if present
        if person_name.lower().endswith("'s"):
            person_name = person_name[:-2]
        elif person_name.lower().endswith("'s"):  # curly apostrophe
            person_name = person_name[:-2]
        household_id = session_attr.get("household_id")

        db = DynamoDBService()
        person = db.get_person_by_name(household_id, person_name)

        if not person:
            response_builder = ResponseBuilder()
            speak_output = response_builder.error_person_not_found(person_name)
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask("Whose threshold should I set?")
                .response
            )

        vital_type = vital_type_slot.value.lower() if vital_type_slot and vital_type_slot.value else None
        threshold = threshold_slot.value.lower() if threshold_slot and threshold_slot.value else "normal"
        value = int(value_slot.value) if value_slot and value_slot.value else None
        value2 = int(value2_slot.value) if value2_slot and value2_slot.value else None

        if not vital_type or not value:
            return (
                handler_input.response_builder
                .speak("What vital sign and value should I set?")
                .ask("What threshold?")
                .response
            )

        # Update thresholds
        thresholds = person.thresholds

        if "blood pressure" in vital_type or "bp" in vital_type:
            if value2:  # Full BP: systolic over diastolic
                thresholds.bp_systolic_high = value + 10
                thresholds.bp_systolic_low = value - 10
                thresholds.bp_diastolic_high = value2 + 10
                thresholds.bp_diastolic_low = value2 - 10
            elif "systolic" in vital_type:
                if threshold == "high":
                    thresholds.bp_systolic_high = value
                else:
                    thresholds.bp_systolic_low = value
            elif "diastolic" in vital_type:
                if threshold == "high":
                    thresholds.bp_diastolic_high = value
                else:
                    thresholds.bp_diastolic_low = value
        elif "temperature" in vital_type or "temp" in vital_type:
            if threshold == "high":
                thresholds.temp_high_f = float(value)
            else:
                thresholds.temp_low_f = float(value)
        elif "oxygen" in vital_type or "spo2" in vital_type or "o2" in vital_type:
            thresholds.spo2_low = value
        elif "heart" in vital_type or "pulse" in vital_type:
            if threshold == "high":
                thresholds.pulse_high = value
            else:
                thresholds.pulse_low = value

        db.update_person(household_id, person)

        speak_output = f"Updated {person.name}'s {vital_type} threshold."
        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )


class SetTemperatureUnitIntentHandler(AbstractRequestHandler):
    """Handle SetTemperatureUnitIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SetTemperatureUnitIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        unit_slot = slots.get("temperatureUnit")
        if not unit_slot or not unit_slot.value:
            return (
                handler_input.response_builder
                .speak("Should I use Fahrenheit or Celsius?")
                .ask("Fahrenheit or Celsius?")
                .response
            )

        unit = unit_slot.value.lower()
        if "celsius" in unit or "c" == unit:
            unit_code = "C"
            unit_name = "Celsius"
        else:
            unit_code = "F"
            unit_name = "Fahrenheit"

        config = session_attr.get("config", {})
        config["temperature_unit"] = unit_code
        session_attr["config_dirty"] = True

        speak_output = f"I'll use {unit_name} for temperatures."
        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )


class SetVerbosityIntentHandler(AbstractRequestHandler):
    """Handle SetVerbosityIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SetVerbosityIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        verbosity_slot = slots.get("verbosity")
        if not verbosity_slot or not verbosity_slot.value:
            return (
                handler_input.response_builder
                .speak("Should I use brief or full confirmations?")
                .ask("Brief or full?")
                .response
            )

        verbosity = verbosity_slot.value.lower()
        if "full" in verbosity or "detailed" in verbosity:
            verbosity_code = "full"
            verbosity_name = "detailed"
        else:
            verbosity_code = "brief"
            verbosity_name = "brief"

        config = session_attr.get("config", {})
        config["verbosity"] = verbosity_code
        session_attr["config_dirty"] = True

        speak_output = f"I'll use {verbosity_name} confirmations."
        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )


class SetRetentionIntentHandler(AbstractRequestHandler):
    """Handle SetRetentionIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SetRetentionIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots

        duration_slot = slots.get("duration")
        unit_slot = slots.get("unit")

        if not duration_slot or not duration_slot.value:
            return (
                handler_input.response_builder
                .speak("How long should I keep logs?")
                .ask("How many days, weeks, or months?")
                .response
            )

        duration = int(duration_slot.value)
        unit = unit_slot.value.lower() if unit_slot and unit_slot.value else "days"

        # Convert to days
        if "week" in unit:
            days = duration * 7
        elif "month" in unit:
            days = duration * 30
        elif "year" in unit:
            days = duration * 365
        else:
            days = duration

        # Enforce minimum 30 days
        if days < 30:
            return (
                handler_input.response_builder
                .speak("The minimum retention is 30 days to prevent accidental data loss.")
                .ask("Would you like to set it to 30 days?")
                .response
            )

        config = session_attr.get("config", {})
        config["retention_days"] = days
        session_attr["config_dirty"] = True

        speak_output = f"I'll keep logs for {duration} {unit}."
        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )


class GetSettingsIntentHandler(AbstractRequestHandler):
    """Handle GetSettingsIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("GetSettingsIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        config = session_attr.get("config", {})
        persons = session_attr.get("persons", {})

        parts = ["Here are your settings."]

        # People
        person_names = [p["name"] for p in persons.values()]
        if person_names:
            parts.append(f"People: {', '.join(person_names)}.")

        # Primary
        primary_id = config.get("primary_person_id")
        if primary_id and primary_id in persons:
            parts.append(f"Primary: {persons[primary_id]['name']}.")

        # Email
        email = config.get("email")
        if email:
            verified = "verified" if config.get("email_verified") else "not verified"
            parts.append(f"Email: {email}, {verified}.")
        else:
            parts.append("No email configured.")

        # Units and settings
        temp_unit = "Fahrenheit" if config.get("temperature_unit") == "F" else "Celsius"
        parts.append(f"Temperature: {temp_unit}.")

        verbosity = config.get("verbosity", "brief")
        parts.append(f"Confirmations: {verbosity}.")

        retention = config.get("retention_days", 365)
        parts.append(f"Retention: {retention} days.")

        speak_output = " ".join(parts)
        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("What would you like to change?")
            .response
        )


class SkipIntentHandler(AbstractRequestHandler):
    """Handle SkipIntent during setup."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SkipIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        setup_state = session_attr.get("setup_state")
        response_builder = ResponseBuilder()

        if setup_state == "awaiting_email":
            # Skip email, complete setup
            config = session_attr.get("config", {})
            config["setup_complete"] = True
            session_attr["config_dirty"] = True
            session_attr.pop("setup_state", None)
            speak_output = response_builder.setup_complete()
        else:
            speak_output = "Okay, skipped. What would you like to do?"

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("What would you like to do?")
            .response
        )
