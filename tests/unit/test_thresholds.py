"""Tests for vital sign threshold checking."""

import pytest
from src.utils.thresholds import check_thresholds, ThresholdWarning
from src.models.entry import VitalData, VitalType
from src.models.person import Person, VitalThresholds, DEFAULT_THRESHOLDS


class TestCheckThresholds:
    """Tests for check_thresholds function."""

    def test_normal_bp_no_warning(self):
        """Should return no warnings for normal blood pressure."""
        vital_data = VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=120,
            diastolic=80,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 0

    def test_high_systolic_warning(self):
        """Should warn for high systolic BP."""
        vital_data = VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=160,
            diastolic=80,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].vital_type == VitalType.BLOOD_PRESSURE
        assert warnings[0].is_high is True

    def test_low_systolic_warning(self):
        """Should warn for low systolic BP."""
        vital_data = VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=85,
            diastolic=60,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].is_high is False

    def test_high_diastolic_warning(self):
        """Should warn for high diastolic BP."""
        vital_data = VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=130,
            diastolic=95,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].vital_type == VitalType.BLOOD_PRESSURE

    def test_bp_with_high_pulse_warning(self):
        """Should warn for high pulse included with BP."""
        vital_data = VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=120,
            diastolic=80,
            heart_rate=110,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].vital_type == VitalType.HEART_RATE

    def test_normal_temp_no_warning(self):
        """Should return no warnings for normal temperature."""
        vital_data = VitalData(
            vital_type=VitalType.TEMPERATURE,
            temperature=98.6,
            temperature_unit="F",
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 0

    def test_high_temp_warning(self):
        """Should warn for high temperature (fever)."""
        vital_data = VitalData(
            vital_type=VitalType.TEMPERATURE,
            temperature=101.5,
            temperature_unit="F",
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].is_high is True

    def test_low_temp_warning(self):
        """Should warn for low temperature."""
        vital_data = VitalData(
            vital_type=VitalType.TEMPERATURE,
            temperature=96.0,
            temperature_unit="F",
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].is_high is False

    def test_celsius_temp_conversion(self):
        """Should handle Celsius temperatures correctly."""
        vital_data = VitalData(
            vital_type=VitalType.TEMPERATURE,
            temperature=39.0,  # About 102.2F - high
            temperature_unit="C",
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].is_high is True

    def test_normal_spo2_no_warning(self):
        """Should return no warnings for normal SpO2."""
        vital_data = VitalData(
            vital_type=VitalType.SPO2,
            spo2=98,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 0

    def test_low_spo2_warning(self):
        """Should warn for low SpO2."""
        vital_data = VitalData(
            vital_type=VitalType.SPO2,
            spo2=91,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].is_high is False

    def test_normal_heart_rate_no_warning(self):
        """Should return no warnings for normal heart rate."""
        vital_data = VitalData(
            vital_type=VitalType.HEART_RATE,
            heart_rate=75,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 0

    def test_high_heart_rate_warning(self):
        """Should warn for high heart rate."""
        vital_data = VitalData(
            vital_type=VitalType.HEART_RATE,
            heart_rate=120,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].is_high is True

    def test_low_heart_rate_warning(self):
        """Should warn for low heart rate (bradycardia)."""
        vital_data = VitalData(
            vital_type=VitalType.HEART_RATE,
            heart_rate=50,
        )
        warnings = check_thresholds(vital_data)
        assert len(warnings) == 1
        assert warnings[0].is_high is False

    def test_custom_thresholds(self):
        """Should use custom thresholds when person provided."""
        person = Person(
            name="Mom",
            thresholds=VitalThresholds(
                bp_systolic_high=150,  # Higher threshold
            ),
        )
        vital_data = VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=145,  # Would trigger default, not custom
            diastolic=80,
        )
        warnings = check_thresholds(vital_data, person)
        assert len(warnings) == 0  # No warning with custom threshold

    def test_warning_message_includes_person_name(self):
        """Should include person name in warning message."""
        person = Person(name="Dad")
        vital_data = VitalData(
            vital_type=VitalType.BLOOD_PRESSURE,
            systolic=160,
            diastolic=80,
        )
        warnings = check_thresholds(vital_data, person)
        assert "Dad" in warnings[0].message


class TestDefaultThresholds:
    """Tests for default threshold values."""

    def test_bp_systolic_defaults(self):
        """Should have correct BP systolic defaults."""
        assert DEFAULT_THRESHOLDS.bp_systolic_high == 140
        assert DEFAULT_THRESHOLDS.bp_systolic_low == 90

    def test_bp_diastolic_defaults(self):
        """Should have correct BP diastolic defaults."""
        assert DEFAULT_THRESHOLDS.bp_diastolic_high == 90
        assert DEFAULT_THRESHOLDS.bp_diastolic_low == 60

    def test_temp_defaults(self):
        """Should have correct temperature defaults."""
        assert DEFAULT_THRESHOLDS.temp_high_f == 99.5
        assert DEFAULT_THRESHOLDS.temp_low_f == 97.0

    def test_spo2_default(self):
        """Should have correct SpO2 default."""
        assert DEFAULT_THRESHOLDS.spo2_low == 94

    def test_pulse_defaults(self):
        """Should have correct pulse defaults."""
        assert DEFAULT_THRESHOLDS.pulse_high == 100
        assert DEFAULT_THRESHOLDS.pulse_low == 60
