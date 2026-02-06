"""Vital sign threshold checking."""

from dataclasses import dataclass
from typing import Optional

from ..models.entry import VitalData, VitalType
from ..models.person import Person, VitalThresholds, DEFAULT_THRESHOLDS


@dataclass
class ThresholdWarning:
    """A warning about a vital sign exceeding thresholds."""

    vital_type: VitalType
    message: str
    is_high: bool  # True if above threshold, False if below


def check_thresholds(
    vital_data: VitalData,
    person: Optional[Person] = None,
    temperature_unit: str = "F",
) -> list[ThresholdWarning]:
    """
    Check vital signs against thresholds and return any warnings.

    Args:
        vital_data: The vital sign data to check
        person: The person (for custom thresholds), or None for defaults
        temperature_unit: "F" or "C" for temperature display

    Returns:
        List of threshold warnings (empty if all values are normal)
    """
    thresholds = person.thresholds if person else DEFAULT_THRESHOLDS
    warnings: list[ThresholdWarning] = []
    person_name = person.name if person else "the patient"

    if vital_data.vital_type == VitalType.BLOOD_PRESSURE:
        warnings.extend(
            _check_blood_pressure(vital_data, thresholds, person_name)
        )

    elif vital_data.vital_type == VitalType.TEMPERATURE:
        warnings.extend(
            _check_temperature(vital_data, thresholds, person_name, temperature_unit)
        )

    elif vital_data.vital_type == VitalType.SPO2:
        warnings.extend(_check_spo2(vital_data, thresholds, person_name))

    elif vital_data.vital_type == VitalType.HEART_RATE:
        warnings.extend(_check_heart_rate(vital_data, thresholds, person_name))

    return warnings


def _check_blood_pressure(
    vital_data: VitalData,
    thresholds: VitalThresholds,
    person_name: str,
) -> list[ThresholdWarning]:
    """Check blood pressure against thresholds."""
    warnings = []

    if vital_data.systolic is not None:
        if vital_data.systolic > thresholds.bp_systolic_high:
            warnings.append(
                ThresholdWarning(
                    vital_type=VitalType.BLOOD_PRESSURE,
                    message=f"That blood pressure is above {person_name}'s normal range.",
                    is_high=True,
                )
            )
        elif vital_data.systolic < thresholds.bp_systolic_low:
            warnings.append(
                ThresholdWarning(
                    vital_type=VitalType.BLOOD_PRESSURE,
                    message=f"That blood pressure is below {person_name}'s normal range.",
                    is_high=False,
                )
            )

    if vital_data.diastolic is not None:
        if vital_data.diastolic > thresholds.bp_diastolic_high:
            if not any(w.vital_type == VitalType.BLOOD_PRESSURE for w in warnings):
                warnings.append(
                    ThresholdWarning(
                        vital_type=VitalType.BLOOD_PRESSURE,
                        message=f"That blood pressure is above {person_name}'s normal range.",
                        is_high=True,
                    )
                )
        elif vital_data.diastolic < thresholds.bp_diastolic_low:
            if not any(w.vital_type == VitalType.BLOOD_PRESSURE for w in warnings):
                warnings.append(
                    ThresholdWarning(
                        vital_type=VitalType.BLOOD_PRESSURE,
                        message=f"That blood pressure is below {person_name}'s normal range.",
                        is_high=False,
                    )
                )

    # Also check heart rate if included with BP
    if vital_data.heart_rate is not None:
        if vital_data.heart_rate > thresholds.pulse_high:
            warnings.append(
                ThresholdWarning(
                    vital_type=VitalType.HEART_RATE,
                    message=f"That pulse is above {person_name}'s normal range.",
                    is_high=True,
                )
            )
        elif vital_data.heart_rate < thresholds.pulse_low:
            warnings.append(
                ThresholdWarning(
                    vital_type=VitalType.HEART_RATE,
                    message=f"That pulse is below {person_name}'s normal range.",
                    is_high=False,
                )
            )

    return warnings


def _check_temperature(
    vital_data: VitalData,
    thresholds: VitalThresholds,
    person_name: str,
    temperature_unit: str,
) -> list[ThresholdWarning]:
    """Check temperature against thresholds."""
    warnings = []

    if vital_data.temperature is None:
        return warnings

    # Convert to Fahrenheit for comparison if needed
    temp_f = vital_data.temperature
    if vital_data.temperature_unit == "C":
        temp_f = vital_data.temperature * 9 / 5 + 32

    if temp_f > thresholds.temp_high_f:
        warnings.append(
            ThresholdWarning(
                vital_type=VitalType.TEMPERATURE,
                message=f"That temperature is above {person_name}'s normal range.",
                is_high=True,
            )
        )
    elif temp_f < thresholds.temp_low_f:
        warnings.append(
            ThresholdWarning(
                vital_type=VitalType.TEMPERATURE,
                message=f"That temperature is below {person_name}'s normal range.",
                is_high=False,
            )
        )

    return warnings


def _check_spo2(
    vital_data: VitalData,
    thresholds: VitalThresholds,
    person_name: str,
) -> list[ThresholdWarning]:
    """Check SpO2 against thresholds."""
    warnings = []

    if vital_data.spo2 is not None and vital_data.spo2 < thresholds.spo2_low:
        warnings.append(
            ThresholdWarning(
                vital_type=VitalType.SPO2,
                message=f"That oxygen level is below {person_name}'s normal range.",
                is_high=False,
            )
        )

    return warnings


def _check_heart_rate(
    vital_data: VitalData,
    thresholds: VitalThresholds,
    person_name: str,
) -> list[ThresholdWarning]:
    """Check heart rate against thresholds."""
    warnings = []

    if vital_data.heart_rate is not None:
        if vital_data.heart_rate > thresholds.pulse_high:
            warnings.append(
                ThresholdWarning(
                    vital_type=VitalType.HEART_RATE,
                    message=f"That heart rate is above {person_name}'s normal range.",
                    is_high=True,
                )
            )
        elif vital_data.heart_rate < thresholds.pulse_low:
            warnings.append(
                ThresholdWarning(
                    vital_type=VitalType.HEART_RATE,
                    message=f"That heart rate is below {person_name}'s normal range.",
                    is_high=False,
                )
            )

    return warnings
