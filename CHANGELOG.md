# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.9.0-beta] - 2026-02-11

### Added
- **Core Alexa Skill Implementation**: Complete MVP with ASK SDK for Python
- **Vital Signs Logging**: Track blood pressure, temperature, oxygen saturation, heart rate, weight, blood sugar
- **Symptom & Activity Tracking**: Log symptoms, medications, activities, meals, and custom observations
- **Seizure Tracking**: Severity-based logging with confirmation flow
- **Multi-Person Household Support**: Track multiple people with person aliases and custom thresholds
- **PDF Report Generation**: Generate medical reports with S3 signed URLs for email-free access
- **Email Integration**: SES-based email verification and report delivery
- **Natural Language Time Parsing**: Support for relative and absolute time references
- **Data Export**: JSON/CSV export for GDPR data portability
- **Medical Disclaimer**: First-run disclaimer, report footer, threshold warnings
- **Data Deletion Commands**: GDPR/CCPA compliance with household and per-person deletion
- **Interaction Model**: 25+ intents with comprehensive slot types and utterance patterns
- **DynamoDB Schema**: Efficient person+time queries with Global Secondary Index
- **S3 Storage**: Secure report storage with 7-day lifecycle policy
- **Comprehensive Test Suite**: 74 passing tests (unit + integration with moto)

### Changed
- **Person Name Handling**: Strip possessive forms (e.g., "Lisa's" → "Lisa") to handle Alexa transcription
- **Import Paths**: Changed from relative to absolute imports for Lambda compatibility
- **Slot Names**: Corrected for consistency (`spo2` → `oxygenLevel`, `value2` → `maxValue`, `unit` → `temperatureUnit`)

### Fixed
- **Duplicate Person Check**: Prevent adding the same person twice to a household
- **PHI Logging**: Use error IDs only in logs, not full entry data

### Security
- **Encryption**: DynamoDB server-side encryption and S3 AES-256 encryption
- **Access Control**: S3 public access blocking, presigned URLs with expiration
- **Point-in-Time Recovery**: Enabled for DynamoDB tables
- **Email Verification**: Required before report delivery

## [0.1.0] - 2026-02-05

### Added
- Initial SAM template skeleton
- Basic Lambda handler structure
- Project documentation and specification

---

**Note**: This is pre-release beta software. Not intended for medical diagnosis or treatment decisions.
