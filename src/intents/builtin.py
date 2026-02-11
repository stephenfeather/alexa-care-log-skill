"""Built-in Amazon intent handlers for Care Log skill."""

import logging

from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils import is_intent_name
from ask_sdk_model import Response

from utils.responses import ResponseBuilder

logger = logging.getLogger(__name__)


class HelpIntentHandler(AbstractRequestHandler):
    """Handle AMAZON.HelpIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AMAZON.HelpIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        response_builder = ResponseBuilder()
        speak_output = response_builder.help_message()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(speak_output)
            .response
        )


class CancelStopIntentHandler(AbstractRequestHandler):
    """Handle AMAZON.CancelIntent and AMAZON.StopIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return (
            is_intent_name("AMAZON.CancelIntent")(handler_input)
            or is_intent_name("AMAZON.StopIntent")(handler_input)
        )

    def handle(self, handler_input: HandlerInput) -> Response:
        response_builder = ResponseBuilder()
        speak_output = response_builder.goodbye()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .set_should_end_session(True)
            .response
        )


class FallbackIntentHandler(AbstractRequestHandler):
    """Handle AMAZON.FallbackIntent."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AMAZON.FallbackIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        speak_output = (
            "I'm not sure what you mean. You can log vitals, activities, "
            "or symptoms. Say 'help' for more options."
        )

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(speak_output)
            .response
        )


class YesIntentHandler(AbstractRequestHandler):
    """Handle AMAZON.YesIntent for confirmations."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AMAZON.YesIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        pending_action = session_attr.get("pending_action")

        if pending_action == "delete_entry":
            # Import here to avoid circular dependency
            from .corrections import execute_delete_entry
            return execute_delete_entry(handler_input)

        elif pending_action == "delete_all_data":
            from .privacy import execute_delete_all_data
            return execute_delete_all_data(handler_input)

        elif pending_action == "delete_person_data":
            from .privacy import execute_delete_person_data
            return execute_delete_person_data(handler_input)

        elif pending_action == "confirm_seizure_person":
            from .seizure import continue_seizure_logging
            return continue_seizure_logging(handler_input)

        else:
            speak_output = "I'm not sure what you're confirming. What would you like to do?"
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask(speak_output)
                .response
            )


class NoIntentHandler(AbstractRequestHandler):
    """Handle AMAZON.NoIntent for canceling confirmations."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("AMAZON.NoIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes

        # Clear any pending action
        session_attr.pop("pending_action", None)
        session_attr.pop("pending_delete_sk", None)
        session_attr.pop("pending_seizure", None)

        speak_output = "Okay, canceled. What else would you like to do?"

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("What else would you like to do?")
            .response
        )


class CanFulfillIntentRequestHandler(AbstractRequestHandler):
    """Handle CanFulfillIntentRequest for Name Free Interaction.

    This handler responds to Alexa's queries about whether the skill
    can handle a given intent. Required when CAN_FULFILL_INTENT_REQUEST
    interface is enabled.
    """

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return handler_input.request_envelope.request.object_type == "CanFulfillIntentRequest"

    def handle(self, handler_input: HandlerInput) -> Response:
        from ask_sdk_model.canfulfill import CanFulfillIntent, CanFulfillIntentValues

        intent_name = handler_input.request_envelope.request.intent.name
        logger.info(f"CanFulfillIntentRequest for: {intent_name}")

        # List of intents this skill can fulfill
        supported_intents = {
            "LogBloodPressureIntent",
            "LogTemperatureIntent",
            "LogOxygenIntent",
            "LogHeartRateIntent",
            "LogActivityIntent",
            "LogSymptomIntent",
            "LogSeizureIntent",
            "SeizureDurationIntent",
            "SeizureSeverityIntent",
            "SetPersonContextIntent",
            "AddPersonIntent",
            "AddAliasIntent",
            "SetPrimaryPersonIntent",
            "SetEmailIntent",
            "VerifyEmailIntent",
            "ResendVerificationIntent",
            "SetThresholdIntent",
            "SetTemperatureUnitIntent",
            "SetVerbosityIntent",
            "SetRetentionIntent",
            "GetSettingsIntent",
            "SendReportIntent",
            "DeleteLastEntryIntent",
            "ModifyLastEntryIntent",
            "DeleteAllDataIntent",
            "DeletePersonDataIntent",
            "ExportDataIntent",
            "SkipIntent",
        }

        if intent_name in supported_intents:
            can_fulfill_value = CanFulfillIntentValues.YES
        else:
            can_fulfill_value = CanFulfillIntentValues.NO

        return handler_input.response_builder.set_can_fulfill_intent(
            CanFulfillIntent(can_fulfill=can_fulfill_value)
        ).response
