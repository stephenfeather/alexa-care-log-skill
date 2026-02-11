"""Lambda handler entry point for Care Log Alexa skill."""

import logging

from ask_sdk_core.skill_builder import CustomSkillBuilder
from ask_sdk_core.api_client import DefaultApiClient

# Import intent handlers
from intents.launch import LaunchRequestHandler, SessionEndedRequestHandler
from intents.builtin import (
    HelpIntentHandler,
    CancelStopIntentHandler,
    FallbackIntentHandler,
    YesIntentHandler,
    NoIntentHandler,
    CanFulfillIntentRequestHandler,
)
from intents.setup import (
    AddPersonIntentHandler,
    AddAliasIntentHandler,
    SetPrimaryPersonIntentHandler,
    SetEmailIntentHandler,
    VerifyEmailIntentHandler,
    ResendVerificationIntentHandler,
    SetThresholdIntentHandler,
    SetTemperatureUnitIntentHandler,
    SetVerbosityIntentHandler,
    SetRetentionIntentHandler,
    GetSettingsIntentHandler,
    SkipIntentHandler,
)
from intents.logging import (
    LogBloodPressureIntentHandler,
    LogTemperatureIntentHandler,
    LogOxygenIntentHandler,
    LogHeartRateIntentHandler,
    LogActivityIntentHandler,
    LogSymptomIntentHandler,
    SetPersonContextIntentHandler,
)
from intents.seizure import (
    LogSeizureIntentHandler,
    SeizureDurationIntentHandler,
    SeizureSeverityIntentHandler,
)
from intents.corrections import (
    DeleteLastEntryIntentHandler,
    ModifyLastEntryIntentHandler,
)
from intents.reports import SendReportIntentHandler
from intents.privacy import (
    DeleteAllDataIntentHandler,
    DeletePersonDataIntentHandler,
    ExportDataIntentHandler,
)

# Import interceptors
from interceptors.request import (
    LoggingRequestInterceptor,
    LoadConfigInterceptor,
    TimezoneInterceptor,
)
from interceptors.response import (
    LoggingResponseInterceptor,
    SaveConfigInterceptor,
    ErrorHandler,
)

# Configure logging
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# Create skill builder with API client for device settings
sb = CustomSkillBuilder(api_client=DefaultApiClient())

# Register request handlers (order matters - first match wins)
sb.add_request_handler(LaunchRequestHandler())
sb.add_request_handler(SessionEndedRequestHandler())
sb.add_request_handler(CanFulfillIntentRequestHandler())

# Setup handlers
sb.add_request_handler(AddPersonIntentHandler())
sb.add_request_handler(AddAliasIntentHandler())
sb.add_request_handler(SetPrimaryPersonIntentHandler())
sb.add_request_handler(SetEmailIntentHandler())
sb.add_request_handler(VerifyEmailIntentHandler())
sb.add_request_handler(ResendVerificationIntentHandler())
sb.add_request_handler(SetThresholdIntentHandler())
sb.add_request_handler(SetTemperatureUnitIntentHandler())
sb.add_request_handler(SetVerbosityIntentHandler())
sb.add_request_handler(SetRetentionIntentHandler())
sb.add_request_handler(GetSettingsIntentHandler())
sb.add_request_handler(SkipIntentHandler())

# Logging handlers
sb.add_request_handler(LogBloodPressureIntentHandler())
sb.add_request_handler(LogTemperatureIntentHandler())
sb.add_request_handler(LogOxygenIntentHandler())
sb.add_request_handler(LogHeartRateIntentHandler())
sb.add_request_handler(LogActivityIntentHandler())
sb.add_request_handler(LogSymptomIntentHandler())
sb.add_request_handler(SetPersonContextIntentHandler())

# Seizure handlers
sb.add_request_handler(LogSeizureIntentHandler())
sb.add_request_handler(SeizureDurationIntentHandler())
sb.add_request_handler(SeizureSeverityIntentHandler())

# Correction handlers
sb.add_request_handler(DeleteLastEntryIntentHandler())
sb.add_request_handler(ModifyLastEntryIntentHandler())

# Report handlers
sb.add_request_handler(SendReportIntentHandler())

# Privacy handlers
sb.add_request_handler(DeleteAllDataIntentHandler())
sb.add_request_handler(DeletePersonDataIntentHandler())
sb.add_request_handler(ExportDataIntentHandler())

# Built-in intent handlers (register last as fallbacks)
sb.add_request_handler(HelpIntentHandler())
sb.add_request_handler(CancelStopIntentHandler())
sb.add_request_handler(FallbackIntentHandler())
sb.add_request_handler(YesIntentHandler())
sb.add_request_handler(NoIntentHandler())

# Register request interceptors
sb.add_global_request_interceptor(LoggingRequestInterceptor())
sb.add_global_request_interceptor(LoadConfigInterceptor())
sb.add_global_request_interceptor(TimezoneInterceptor())

# Register response interceptors
sb.add_global_response_interceptor(LoggingResponseInterceptor())
sb.add_global_response_interceptor(SaveConfigInterceptor())

# Register exception handlers
sb.add_exception_handler(ErrorHandler())

# Lambda handler
handler = sb.lambda_handler()
