"""Launch and session handlers for Care Log skill."""

import logging

from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils import is_request_type
from ask_sdk_model import Response

from ..utils.responses import ResponseBuilder

logger = logging.getLogger(__name__)


class LaunchRequestHandler(AbstractRequestHandler):
    """Handle skill launch."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_request_type("LaunchRequest")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))

        # Check if setup is complete
        if not config.get("setup_complete"):
            # First-run experience
            speak_output = response_builder.welcome_first_run()
            session_attr["setup_state"] = "awaiting_person"
        else:
            # Normal launch
            persons = session_attr.get("persons", {})
            primary_id = config.get("primary_person_id")

            # Set context to primary person if available
            if primary_id and primary_id in persons:
                primary_name = persons[primary_id]["name"]
                session_attr["current_person_id"] = primary_id
                speak_output = response_builder.session_start(primary_name)
            else:
                speak_output = response_builder.session_start()

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask(speak_output)
            .response
        )


class SessionEndedRequestHandler(AbstractRequestHandler):
    """Handle session end."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_request_type("SessionEndedRequest")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        # Get reason for session end
        request = handler_input.request_envelope.request
        reason = request.reason if hasattr(request, "reason") else "unknown"
        logger.info(f"Session ended: {reason}")

        # Note: Session attributes are automatically cleared
        # Any cleanup is handled by response interceptors

        return handler_input.response_builder.response
