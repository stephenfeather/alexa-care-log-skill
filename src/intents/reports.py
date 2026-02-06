"""Report generation intent handler."""

import logging

from ask_sdk_core.dispatch_components import AbstractRequestHandler
from ask_sdk_core.handler_input import HandlerInput
from ask_sdk_core.utils import is_intent_name
from ask_sdk_model import Response

from ..services.dynamodb import DynamoDBService
from ..services.time_parser import TimeParser
from ..services.report import ReportService
from ..services.email import EmailService
from ..utils.responses import ResponseBuilder

logger = logging.getLogger(__name__)


class SendReportIntentHandler(AbstractRequestHandler):
    """Handle SendReportIntent - generate and email PDF report."""

    def can_handle(self, handler_input: HandlerInput) -> bool:
        return is_intent_name("SendReportIntent")(handler_input)

    def handle(self, handler_input: HandlerInput) -> Response:
        session_attr = handler_input.attributes_manager.session_attributes
        slots = handler_input.request_envelope.request.intent.slots
        config = session_attr.get("config", {})
        response_builder = ResponseBuilder(verbosity=config.get("verbosity", "brief"))
        household_id = session_attr.get("household_id")

        # Check email is configured
        email = config.get("email")
        if not email:
            speak_output = response_builder.error_no_email()
            return (
                handler_input.response_builder
                .speak(speak_output)
                .ask("What email should I send reports to?")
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

        # Parse time range
        time_range_slot = slots.get("timeRange")
        time_range_phrase = (
            time_range_slot.value if time_range_slot and time_range_slot.value
            else "last week"
        )

        timezone = session_attr.get("resolved_timezone", "America/New_York")
        time_parser = TimeParser(timezone)
        start_date, end_date = time_parser.get_date_range(time_range_phrase)

        # Query entries
        db = DynamoDBService()
        entries = db.query_entries(
            household_id,
            start_time=start_date,
            end_time=end_date,
        )

        if not entries:
            return (
                handler_input.response_builder
                .speak(f"There are no entries for {time_range_phrase}.")
                .ask("Would you like to try a different time range?")
                .response
            )

        # Get persons for report
        persons = db.get_all_persons(household_id)

        # Generate report
        try:
            report_service = ReportService()
            pdf_bytes = report_service.generate_report(
                entries=entries,
                persons=persons,
                start_date=start_date,
                end_date=end_date,
                household_id=household_id,
            )

            # Upload to S3
            report_url = report_service.upload_report(pdf_bytes, household_id)

            # Format date range for email
            date_format = "%B %d, %Y"
            date_range_str = f"{start_date.strftime(date_format)} - {end_date.strftime(date_format)}"

            # Send email
            email_service = EmailService()
            sent = email_service.send_report_email(
                email=email,
                report_url=report_url,
                date_range=date_range_str,
                entry_count=len(entries),
            )

            if sent:
                speak_output = response_builder.report_sending(
                    time_range_phrase, len(entries)
                )
            else:
                speak_output = "I couldn't send the report email right now. Please try again later."

        except Exception as e:
            logger.error(f"Report generation failed: {e}")
            speak_output = "I had trouble generating the report. Please try again later."

        return (
            handler_input.response_builder
            .speak(speak_output)
            .ask("Anything else?")
            .response
        )
