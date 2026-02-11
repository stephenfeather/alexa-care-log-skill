# Release Notes

## v0.9.0-beta (2026-02-11)

### Overview

This is the initial beta release of the Care Log Alexa skill, a voice-first health logging tool for family caregivers. Care Log enables hands-free tracking of vital signs, activities, symptoms, and health events for household members, with secure PDF report generation for sharing with care teams.

**Status:** Beta - suitable for personal/family testing. Not HIPAA certified.

**Invocation:** "Alexa, open Care Log"

### Key Features

#### Core Logging Capabilities

- **Vital Signs Logging**
  - Blood pressure (systolic/diastolic with optional pulse)
  - Temperature (Fahrenheit or Celsius)
  - Oxygen saturation (SpO2) with oxygen source tracking
  - Heart rate/pulse
  - Automatic threshold warnings for out-of-range values

- **Activity Tracking**
  - 20+ predefined activity types (meals, bathroom, sleep, bathing, dressing, walks, medication, etc.)
  - Natural language time expressions ("this morning", "at 8am", "2 hours ago")
  - Original utterance preservation for context

- **Symptom & Observation Logging**
  - Free-text symptom logging with automatic keyword extraction
  - 25+ symptom keywords recognized (pain, nausea, dizzy, confused, etc.)
  - Verbatim storage for accurate medical records

- **Seizure Logging (Special Handling)**
  - Structured follow-up questions for duration and severity (1-5 scale)
  - Person confirmation required (high-severity event safeguard)
  - Complete event documentation

#### Multi-Person Household Support

- Add unlimited household members with aliases ("Mom", "Mother", "Mary")
- Contextual person tracking with 30-minute session memory
- Primary person fallback for ambiguous requests
- Per-person vital sign threshold customization

#### PDF Report Generation

- On-demand voice-triggered reports ("send last week's report")
- Natural language time ranges (today, last week, past 3 days, etc.)
- Secure delivery via S3 signed URLs (24-hour expiry)
- Reports include:
  - Summary statistics
  - Vital signs data with trend indicators
  - Activity logs
  - Symptom records
  - Medical disclaimer footer

#### Voice-Based Configuration

Complete setup without companion app:
- Add/manage household members
- Email verification (6-digit code)
- Configurable temperature units (F/C)
- Adjustable confirmation verbosity (brief/full)
- Custom vital sign thresholds per person
- Data retention settings (30 days to unlimited)

#### Privacy & Compliance

- **GDPR/CCPA Compliant:**
  - "Delete all my data" command (full household deletion)
  - "Delete all data for [person]" (per-person deletion)
  - "Send me all my data" (data portability export)
- **Security Features:**
  - Household ID derived from SHA-256 hash of Alexa User ID
  - DynamoDB encryption at rest
  - S3 bucket with public access blocked
  - Email verification before report delivery
  - No cross-household data access

#### Smart Interaction Features

- **Session Mode:** Keep skill open for continuous logging
- **One-Shot Logging:** Single-utterance entries ("Alexa, tell Care Log Mom's blood pressure is 120 over 80")
- **Voice Corrections:** Delete or modify last entry
- **Contextual Confirmations:** Brief for normal values, detailed for concerning values
- **Medical Disclaimers:** Automatic reminders that skill is not a medical device

### Technical Architecture

- **Runtime:** Python 3.11 on AWS Lambda
- **Database:** DynamoDB (single-table design with GSI for efficient person/time queries)
- **Storage:** S3 (PDF reports with 7-day lifecycle policy)
- **Email:** Amazon SES (verified sender required)
- **Deployment:** AWS SAM (Serverless Application Model)
- **Interaction Model:** 30+ custom intents, 10 custom slot types, 200+ sample utterances

### Test Results

- **Total Tests:** 74
- **Pass Rate:** 100%
- **Coverage:**
  - DynamoDB operations: 12 tests
  - Household utilities: 6 tests
  - Keyword extraction: 12 tests
  - Threshold validation: 21 tests
  - Time parsing: 23 tests

### Known Issues (Beta)

#### Non-Critical Issues

1. **Deprecation Warnings:** Uses `datetime.utcnow()` (28 warnings)
   - Impact: None - cosmetic warnings only
   - Fix planned: v0.9.1 patch

2. **Email Addresses in CloudWatch Logs**
   - Impact: Low - logs have IAM access controls
   - Mitigation: Production will mask PII
   - Beta status: Acceptable for development/testing

3. **No Rate Limiting on Report Generation**
   - Impact: Low - Lambda concurrency limits provide implicit protection
   - Mitigation: Personal use scope limits abuse risk
   - Production plan: Add explicit rate limiting

4. **Verification Code Randomness**
   - Uses `random.choices()` instead of `secrets` module
   - Impact: Low - 6-digit code with 15-min expiry and 3 attempt limit
   - Production plan: Upgrade to cryptographically secure randomness

#### Infrastructure Notes (Beta Acceptable)

- **S3 CORS:** Currently allows any origin (`*`) - signed URLs provide actual access control
- **SES Policy:** Broad resource scope (`*`) - dev sandbox limits to verified addresses
- Both will be tightened for production release

### Setup & Deployment

#### Prerequisites

1. AWS account with appropriate permissions
2. AWS SAM CLI installed
3. Verified SES sender email address
4. Alexa Developer account

#### Deployment Steps

```bash
# 1. Verify SES sender identity
aws ses verify-email-identity --email-address your-email@example.com

# 2. Build the application
sam build

# 3. Deploy to AWS
sam deploy --guided

# 4. Configure Alexa skill
# - Upload interaction model from skill-package/interactionModels/custom/en-US.json
# - Set Lambda function ARN as skill endpoint
# - Enable skill in Alexa Developer Console
```

#### Environment Variables

Set in SAM deployment:
- `SESFromEmail`: Verified sender email address
- `Environment`: `dev` or `prod`

Auto-configured by SAM:
- `ENTRIES_TABLE`: DynamoDB entries table name
- `CONFIG_TABLE`: DynamoDB config table name
- `REPORTS_BUCKET`: S3 bucket for PDF storage

### Usage Examples

#### First-Time Setup

```
User: "Alexa, open Care Log"
Alexa: "Welcome to Care Log. Let's get you set up. What's the name of the first person you'll be logging for?"
User: "Mom"
Alexa: "Got it, I've added Mom. What email should I send reports to?"
User: "john@example.com"
Alexa: "I'll send a verification code to john@example.com..."
```

#### Session Logging

```
User: "Alexa, open Care Log"
Alexa: "Care Log ready. Who are we logging for?"
User: "Mom"
Alexa: "Got it, logging for Mom. What would you like to record?"
User: "Blood pressure 120 over 80 pulse 72"
Alexa: "Logged. Anything else?"
User: "Temperature 98.6"
Alexa: "Logged. Anything else?"
```

#### One-Shot Logging

```
User: "Alexa, tell Care Log Dad's oxygen is 95 percent on 2 liters"
Alexa: "Logged."
```

#### Report Generation

```
User: "Alexa, ask Care Log to send last week's report"
Alexa: "I'll send last week's report to your email with a secure link. It includes 12 entries for Mom and 8 entries for Dad."
```

### Medical Disclaimer

Care Log is a personal health logging tool, not a medical device. It is:
- NOT FDA-regulated
- NOT HIPAA-certified (follows HIPAA-conscious design for personal use)
- NOT intended to diagnose, treat, cure, or prevent any disease
- NOT a substitute for professional medical advice

Always consult healthcare professionals for medical decisions.

### Limitations (MVP Scope)

The following features are deferred to future releases:

- Multiple care team recipients with per-recipient report preferences
- Proactive reminders and alerts
- Voice queries of historical data ("What was Dad's BP yesterday?")
- Companion web or mobile app
- AWS Comprehend Medical for advanced symptom entity extraction
- Custom activity categories
- Emergency escalation features
- Multi-tenant architecture for care facilities

### Security Audit Summary

- **Critical Issues:** 0
- **High Issues:** 2 (infrastructure config - acceptable for beta)
- **Medium Issues:** 4 (documented with mitigations)
- **Assessment:** RELEASE_APPROVED for beta testing

Full security audit available at: `.claude/cache/agents/aegis/output-20260211-175451.md`

### What's Next

**v0.9.1 (Patch)** - Planned
- Fix deprecation warnings
- Mask PII in CloudWatch logs
- Upgrade to cryptographically secure verification codes

**v1.0 (Production)** - Roadmap
- Tighten S3 CORS and SES policies
- Add rate limiting on report generation
- Comprehensive deployment documentation
- Performance optimization

**v1.x (Future)** - Ideas
- Multi-recipient report delivery
- Companion web dashboard
- Voice queries of historical data
- AWS Comprehend Medical integration

### Support & Feedback

This is a beta release for testing and feedback. Since Care Log is a development-mode skill (not published to Alexa store):

- Access limited to explicitly enabled Amazon accounts
- Testing scope: Personal/family use only
- Feedback: File issues via project repository

### License & Credits

Project: alexa-care-log-skill
Version: 0.9.0-beta
Release Date: February 11, 2026
Built with: AWS SAM, ASK SDK for Python, ReportLab

---

**Note:** This is beta software. Test thoroughly with non-critical data before relying on it for important health tracking.
