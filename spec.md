# Care Log - Alexa Medical Logger Skill

## Overview

An Alexa skill for caregivers to voice-log health information for household members. Designed for personal/family use with a focus on simple, hands-free data collection and PDF report generation for sharing with care team members.

**Invocation Name:** Care Log

---

## Target Users

- **Primary:** Family caregivers managing health for household members
- **Scope:** Household-based tracking (multiple family members)
- **Scale:** Personal use only (single-tenant, development mode skill - not published to Alexa store)

---

## Identity & Authentication

### Household Identification
- **Source:** Derived from Alexa User ID (`context.System.user.userId`)
- **Format:** SHA-256 hash of user ID, truncated to 16 characters
- **Stability:** User ID is stable per skill + Amazon account combination
- **Implication:** Each Amazon account using the skill gets isolated data

### Account Linking
- **Approach:** Not required for MVP

### Email Configuration (Cascading Strategy)
1. **Try Alexa Permissions First:**
   - Request Customer Contact permission (`alexa::profile:email:read`)
   - Use `upsServiceClient.getProfileEmail()` to retrieve Amazon account email
   - If granted and email exists, use automatically (no verification needed - Amazon already verified)
2. **Fallback to Manual Verification:**
   - If permission denied or no email on file, prompt: "I couldn't get your email automatically. What email should I send reports to?"
   - User says: "john@example.com"
   - Skill sends 6-digit verification code via SES
   - User confirms: "My code is 1 2 3 4 5 6"
   - Email stored only after verification
- **Rationale:** Smooth UX when permissions granted; secure fallback otherwise

### Data Isolation
- All DynamoDB queries are partitioned by household ID
- Development mode skill limits access to explicitly enabled users only
- No cross-household data access is possible

---

## Core Features

### 1. Data Types Logged

#### Vital Signs
| Vital | Input Format | Notes |
|-------|--------------|-------|
| Blood Pressure | "120 over 80 pulse 72" | Systolic/diastolic required, pulse optional in same utterance |
| Temperature | Numeric value | Configurable units (Fahrenheit/Celsius) set during setup |
| Oxygen Saturation (SpO2) | "97 percent on room air" | Percentage required, supplemental oxygen notes optional |
| Heart Rate/Pulse | Beats per minute | Can be logged with BP or separately |

#### Activities & Events
Predefined categories covering:
- **Daily Living:** Meals, bathroom, sleep, bathing/hygiene, dressing
- **Health Events:** Falls, pain episodes, confusion, mobility assistance, seizures
- **Social/Emotional:** Visitors, phone calls, mood observations, agitation

Custom categories: Not supported in MVP (predefined list sufficient)

#### Symptoms & Concerns
- Free-text logging (stored verbatim)
- Keyword extraction via predefined symptom word list (pain, nausea, dizzy, tired, etc.)
- **Recognition Caveat:** Keywords extracted from speech-to-text output; misheard words may produce spurious tags. Original utterance is always preserved for context.
- Future: AWS Comprehend Medical integration for advanced entity extraction

#### Seizure Logging (Special Handling)
When a seizure is logged, Alexa follows up with:
1. "How long did it last?"
2. "On a scale of 1 to 5, how severe?"

---

### 2. Person Identification

- **Household Members:** Identified by name only (no medical profiles)
- **Default Behavior:** Contextual default - uses most recent person unless specified
- **Fallback:** Primary person designated during setup is assumed when context unclear
- **Aliases:** Each person can have multiple names (e.g., "Mom", "Mother", "Mary" all map to same person)

#### Misattribution Guardrails
- **Session Start:** Always confirm who we're logging for at start of session ("Logging for Mom. What would you like to record?")
- **Context Expiry:** If >30 minutes since last entry, ask "Who is this for?" rather than assuming
- **One-Shot Mode:** Person must be specified in utterance; if missing, prompt for clarification
- **Confirmation Override:** In verbose mode, every confirmation includes person name ("Logged Mom's temperature")
- **High-Severity Events:** Falls and seizures always require explicit name confirmation, even if context is set ("I heard a fall. Is this for Mom?")

---

### 3. Vital Sign Thresholds

- **Validation:** Configurable per person, with sensible defaults

#### Default Thresholds (Medical Standard Ranges)
| Vital | Low Warning | High Warning |
|-------|-------------|--------------|
| Blood Pressure (Systolic) | < 90 mmHg | > 140 mmHg |
| Blood Pressure (Diastolic) | < 60 mmHg | > 90 mmHg |
| Temperature (°F) | < 97.0 | > 99.5 |
| Temperature (°C) | < 36.1 | > 37.5 |
| SpO2 | < 94% | N/A |
| Heart Rate | < 60 bpm | > 100 bpm |

#### Configuration Methods
1. **MVP - Voice-based setup:**
   - "Set Mom's normal blood pressure to 130 over 85"
   - "Set Dad's low oxygen warning to 92 percent"
   - Stored in DynamoDB config table per person
2. **Future - App card web forms:** (deferred)

#### Warning Behavior
- Warn verbally if logged values exceed configured thresholds (or defaults)
- Warnings are informational only, entry is still logged
- Example: "Logged. Note: that blood pressure is above Mom's normal range."

---

### 4. Interaction Modes

#### One-Shot Logging
- Invocation: "Alexa, tell Care Log Mom's blood pressure is 120 over 80"
- Confirmation: Brief acknowledgment ("Got it" or "Logged")
- No session opened

#### Session Mode
- Invocation: "Alexa, open Care Log"
- Behavior: Timed session stays open for continuous logging
- Timeout: After silence, Alexa asks "Anything else?" before closing
- Duration: 2-3 minutes of inactivity before auto-close

#### Report Requests
- Invocation: "Alexa, tell Care Log to send last week's report"
- Supports natural language time ranges

---

### 5. Timestamp Handling

- **Default:** Current time when logged
- **Past Events:** Supported via natural language ("Log that Mom ate breakfast at 8am")
- **Relative Time:** Parse phrases like "2 hours ago", "this morning"
- **Storage:** Store both parsed timestamp AND original phrase for context

#### Timezone Resolution
- **Source:** Alexa Device Settings API (`/v2/devices/{deviceId}/settings/System.timeZone`)
- **Fallback:** If unavailable, use `America/New_York` and log warning
- **Storage:** All timestamps stored in UTC; timezone stored in config for display

#### Named Time Periods
| Phrase | Interpreted As |
|--------|----------------|
| "this morning" | 6:00 AM - 11:59 AM |
| "this afternoon" | 12:00 PM - 5:59 PM |
| "this evening" | 6:00 PM - 8:59 PM |
| "tonight" / "last night" | 9:00 PM - 5:59 AM |

---

### 6. Confirmations

- **Verbosity:** Configurable per user preference
  - Full readback: "Logged: Mom's blood pressure 120 over 80 at 3:15 PM"
  - Brief: "Got it" or "Logged"
- **Contextual Override:** More detailed confirmation for concerning values regardless of setting
- **One-Shot Mode:** Brief but always includes parsed values for verification
  - Example: "Logged 120 over 80" (not just "Logged")
  - Rationale: User needs confirmation that numbers were heard correctly without needing full verbosity

---

### 7. Voice Corrections

- **Delete:** "Delete last entry" - requires confirmation ("Are you sure you want to delete the blood pressure entry for Mom?")
- **Modify:** "That was wrong, it was 120 not 220" - updates the most recent entry
- Scope: Voice corrections within session; more complex edits via companion app (future)

---

### 8. Ambiguity Handling

#### Precedence Rules
1. **Structured data (vitals, activities):** Parse and validate; reject if unparseable
2. **Free-text (symptoms, observations):** Log verbatim without interpretation
3. **Seizures:** Always trigger structured follow-up questions

#### Examples
| Utterance | Handling |
|-----------|----------|
| "Blood pressure 120 over 80" | Parsed → systolic=120, diastolic=80 |
| "She had a rough night" | Stored verbatim as symptom/observation |
| "Temperature maybe 99 or so" | Parsed → temp=99, original phrase preserved |
| "He's been acting strange" | Stored verbatim, keywords extracted: ["acting strange"] |

- No follow-up questions for ambiguous observations (except seizures)
- Original utterance always preserved alongside any parsed data

---

## Data Storage

### Architecture
- **Database:** DynamoDB
- **Deployment:** AWS SAM
- **Language:** Python
- **PDF Generation:** ReportLab

### Retention
- **Policy:** User-controlled (configurable retention period set during setup)
- **Implementation:** DynamoDB TTL on log entries
- **Minimum:** 30 days (enforced - prevents accidental data loss)
- **Maximum:** Unlimited (no TTL set)
- **Default:** 365 days
- **Report Constraint:** If user requests a report for a date range with deleted data, warn: "Some entries from that period may have been automatically deleted per your retention settings."

### Privacy
- **Compliance Level:** HIPAA-conscious design (follows best practices, not seeking formal certification)
- **Encryption:** DynamoDB encryption at rest (AWS default)
- **Access:** Single admin controls all settings and data

---

## Reports

### Format
- **Type:** PDF document
- **Email Content:** Minimal (Subject: "Care Log Report - [Date Range]")

### Delivery Method (Security Options)
| Method | Security | Implementation |
|--------|----------|----------------|
| **S3 Signed URL (Recommended)** | High | PDF uploaded to S3, email contains time-limited link (24hr expiry) |
| Direct Attachment | Lower | PDF attached to email (sits unencrypted in inbox) |

- **Default:** S3 Signed URL for better security
- Email body: "Your Care Log report is ready. [View Report](signed-url) - This link expires in 24 hours."
- **Rationale:** Health data should not sit unencrypted in email inboxes; signed URLs force TLS and auto-expire

### Content
- **MVP:** Everyone gets same report format
- **Future:** Configurable sections per care team member
- **Visualizations:** Charts included if sufficient data exists, skipped if sparse

### Delivery Trigger
- **Trigger:** On-demand only via voice command
- **Time Range:** Natural language ("Send last week's report", "Send report for the past 3 days")
- **Recipients:** Single email address in MVP (care team sharing deferred)

---

## Setup & Configuration

### Method
- **MVP:** Voice-based setup (fully functional)
- **Future:** Alexa app cards linking to web forms (deferred)
- **Storage:** All configuration in DynamoDB config table

### Voice Setup Commands
| Command | Example |
|---------|---------|
| Add person | "Add a person named Mom" |
| Add alias | "Mom can also be called Mother or Mary" |
| Set primary | "Make Mom the primary person" |
| Set email | "Set my email to john@example.com" (triggers verification) |
| Verify email | "My code is 1 2 3 4 5 6" |
| Set threshold | "Set Mom's normal blood pressure to 130 over 85" |
| Set units | "Use Fahrenheit for temperature" |
| Set verbosity | "Use brief confirmations" or "Use detailed confirmations" |
| Set retention | "Keep logs for 6 months" |
| List settings | "What are my settings?" |

### Configuration Items
| Setting | Description | Default |
|---------|-------------|---------|
| Household members | Names and aliases | Empty (must add at least one) |
| Primary person | Default when context unclear | First person added |
| Vital thresholds | Per-person normal ranges | Medical standard ranges |
| Temperature units | Fahrenheit or Celsius | Fahrenheit |
| Confirmation verbosity | Full readback or brief | Brief |
| Report recipient email | Single email address for reports | None (must configure) |
| Data retention period | How long to keep logs | 365 days |

### First-Run Experience
On first invocation, skill guides through minimum setup:
1. "Welcome to Care Log. Let's get you set up. What's the name of the first person you'll be logging for?"
2. [After person added] "Got it. What email should I send reports to?"
3. [After email verified] "You're all set. Say 'help' anytime to learn what you can do."

---

## Error Handling

### Write Failures
- **Strategy:** Session-level retry with user notification
- **On Failure:**
  1. Store failed entry in session attributes
  2. Notify user: "I'm having trouble saving that. I'll retry."
  3. Retry on next utterance or session close
- **On Session End with Pending Writes:**
  1. Final retry attempt before Lambda terminates
  2. If still failing, log to CloudWatch with full entry data for manual recovery
  3. User is notified: "There was a problem saving your last entry. Please try again."
- **DynamoDB Reliability:** Failures are rare (<0.01%); this handles edge cases

### Recognition Errors
- Log verbatim what was heard
- User can correct via "Delete last entry" + re-log

### SES/Email Failures
- **On Report Send Failure:**
  1. Retry once after 5 second delay
  2. If still failing, notify user: "I couldn't send the report right now. Please try again later."
  3. PDF is not stored (regenerate on retry to ensure fresh data)

---

## Voice Personality

- **Tone:** Warm but efficient
- Friendly acknowledgments, keeps interactions brief
- No excessive small talk or clinical coldness

---

## Medical Disclaimer

### Required Disclaimers
- **First-Run:** During initial setup, include: "Care Log is a personal logging tool, not a medical device. Always consult healthcare professionals for medical decisions."
- **Report Footer:** Every PDF report includes: "This report was generated by Care Log, a personal health logging tool. It is not a medical record and should not replace professional medical advice."
- **Threshold Warnings:** When warning about out-of-range values: "Note: I'm not a medical device. If you're concerned, please contact a healthcare provider."

### Regulatory Position
- **Classification:** Personal wellness/logging tool, not a medical device
- **Not FDA-regulated:** Does not diagnose, treat, or prevent disease
- **Not HIPAA-certified:** HIPAA-conscious design for personal/family use only

---

## Data Privacy & Deletion

### Delete My Data Command
- **Invocation:** "Alexa, tell Care Log to delete all my data"
- **Confirmation:** "This will permanently delete all entries, settings, and household data. This cannot be undone. Are you sure?"
- **On Confirm:**
  1. Delete all items in CareLog-Entries with household's pk
  2. Delete all items in CareLog-Config with household's pk
  3. Confirm: "All your Care Log data has been deleted."
- **Scope:** Deletes everything for the household, not per-person

### Delete Person Data
- **Invocation:** "Alexa, tell Care Log to delete all data for Mom"
- **Confirmation:** "This will delete all entries for Mom and remove her from your household. Are you sure?"
- **On Confirm:** Delete entries where personName matches, remove PERSON record

### Privacy Rights
- **Data Portability:** "Send me all my data" - generates comprehensive PDF with all entries
- **Right to Deletion:** Compliant with GDPR Article 17 and CCPA requirements
- **No Data Sharing:** Data never shared with third parties; stays in user's AWS partition

---

## Invocation Patterns

| Utterance | Behavior |
|-----------|----------|
| "Alexa, open Care Log" | Opens session mode |
| "Alexa, tell Care Log [log entry]" | One-shot logging |
| "Alexa, ask Care Log to send [time range] report" | Triggers report generation |
| "Alexa, tell Care Log delete last entry" | Deletes most recent entry (with confirmation) |
| "Alexa, tell Care Log add a person named [name]" | Adds household member |
| "Alexa, tell Care Log set my email to [email]" | Initiates email verification |
| "Alexa, ask Care Log what are my settings" | Lists current configuration |
| "Alexa, tell Care Log delete all my data" | GDPR/CCPA data deletion (with confirmation) |
| "Alexa, tell Care Log delete all data for [name]" | Delete specific person's data |
| "Alexa, tell Care Log send me all my data" | Data portability export |

---

## Technical Architecture

```
┌─────────────────┐     ┌─────────────────┐     ┌─────────────────┐
│   Alexa Cloud   │────▶│     Lambda      │────▶│    DynamoDB     │
│                 │     │    (Python)     │     │                 │
└─────────────────┘     └────────┬────────┘     └─────────────────┘
                                 │
                    ┌────────────┼────────────┐
                    ▼            ▼            ▼
           ┌──────────────┐ ┌────────┐ ┌─────────────┐
           │  ReportLab   │ │   S3   │ │     SES     │
           │ (PDF Gen)    │ │ (PDFs) │ │   (Email)   │
           └──────────────┘ └────────┘ └─────────────┘
                                 │            │
                                 └─────┬──────┘
                                       ▼
                              Signed URL in Email
```

### AWS Services
- Lambda (Python runtime)
- DynamoDB (log storage, configuration)
- SES (email delivery)
- S3 (PDF storage with signed URL generation for secure report delivery)

### Deployment
- SAM (Serverless Application Model)
- Local testing with ASK CLI simulator
- Manual deployment

---

## MVP Scope

### Included
- ✅ Log vitals: Blood pressure, temperature, SpO2, heart rate/pulse
- ✅ Log activities/events with predefined categories
- ✅ Log symptoms as free-text with keyword extraction
- ✅ Seizure logging with duration + severity follow-up
- ✅ Household-based person tracking with aliases
- ✅ Contextual default person (primary person fallback)
- ✅ Session mode with timed timeout
- ✅ One-shot logging
- ✅ Voice corrections (delete/modify last entry)
- ✅ PDF report generation via voice command
- ✅ Report delivery to single email recipient
- ✅ Natural language time parsing (stored with original phrase)
- ✅ Configurable confirmation verbosity
- ✅ Per-person vital thresholds (voice-configurable with sensible defaults)
- ✅ Basic charts in reports (when data supports it)
- ✅ Voice-based setup (no web forms required)
- ✅ Email verification via code
- ✅ Medical disclaimer (first-run, reports, warnings)
- ✅ GDPR/CCPA data deletion commands
- ✅ Data portability export

### Deferred
- ❌ Multiple care team recipients with per-recipient preferences
- ❌ Configurable report sections per recipient
- ❌ Proactive reminders/alerts
- ❌ Voice queries of past logs ("What was Dad's BP yesterday?")
- ❌ Companion web/mobile app
- ❌ AWS Comprehend Medical for symptom entity extraction
- ❌ Custom activity categories
- ❌ Emergency escalation features
- ❌ CI/CD pipeline
- ❌ Multi-tenant architecture

---

## DynamoDB Schema (Proposed)

### Table: CareLog-Entries
| Attribute | Type | Description |
|-----------|------|-------------|
| pk | String | `HOUSEHOLD#<id>` |
| sk | String | `ENTRY#<timestamp>#<uuid>` |
| personId | String | UUID - stable identifier for person |
| personName | String | Display name (for convenience) |
| entryType | String | `VITAL`, `ACTIVITY`, `SYMPTOM`, `SEIZURE` |
| data | Map | Type-specific data (BP values, temperature, etc.) |
| rawUtterance | String | Original spoken phrase |
| parsedTimestamp | String (ISO8601) | When event occurred |
| loggedTimestamp | String (ISO8601) | When logged |
| timePrecision | String | `exact`, `period`, or `approximate` |
| keywords | List<String> | Extracted symptom keywords |
| ttl | Number | Unix timestamp for auto-deletion |

#### GSI: PersonTimeIndex
| Key | Attribute |
|-----|-----------|
| Partition Key | `personId` |
| Sort Key | `parsedTimestamp` |

Enables efficient queries: "Get all entries for Mom in the last week"

### Table: CareLog-Config
| Attribute | Type | Description |
|-----------|------|-------------|
| pk | String | `HOUSEHOLD#<id>` |
| sk | String | `CONFIG`, `PERSON#<name>`, or `EMAIL_VERIFY` |
| data | Map | Configuration values |

#### CONFIG Record Structure
```json
{
  "primaryPerson": "Mom",
  "temperatureUnit": "F",
  "confirmationVerbosity": "brief",
  "retentionDays": 365,
  "email": "john@example.com",
  "emailVerified": true,
  "timezone": "America/New_York",
  "setupComplete": true
}
```

#### PERSON Record Structure
```json
{
  "personId": "a1b2c3d4-e5f6-7890-abcd-ef1234567890",
  "name": "Mom",
  "aliases": ["Mother", "Mary"],
  "thresholds": {
    "bp_systolic_high": 140,
    "bp_systolic_low": 90,
    "bp_diastolic_high": 90,
    "bp_diastolic_low": 60,
    "temp_high": 99.5,
    "temp_low": 97.0,
    "spo2_low": 94,
    "pulse_high": 100,
    "pulse_low": 60
  }
}
```
Note: `personId` is generated once when person is added; `name` can be changed without affecting data integrity.

#### EMAIL_VERIFY Record Structure (Temporary)
```json
{
  "pendingEmail": "john@example.com",
  "verificationCode": "847291",
  "expiresAt": 1699999999,
  "attempts": 0
}
```

---

## Sample Interactions

### Session Logging
```
User: "Alexa, open Care Log"
Alexa: "Care Log ready. Who are we logging for?"
User: "Mom"
Alexa: "Got it, logging for Mom. What would you like to record?"
User: "Blood pressure 120 over 80 pulse 72"
Alexa: "Logged. Anything else?"
User: "Temperature 98.6"
Alexa: "Logged. Anything else?"
User: "She had a rough night"
Alexa: "Logged. Anything else?"
User: "No"
Alexa: "Okay, goodbye."
```

### One-Shot Logging
```
User: "Alexa, tell Care Log Dad's oxygen is 95 percent on 2 liters"
Alexa: "Logged."
```

### Seizure Logging
```
User: "Alexa, tell Care Log Mom had a seizure"
Alexa: "How long did it last?"
User: "About 2 minutes"
Alexa: "On a scale of 1 to 5, how severe?"
User: "3"
Alexa: "Logged seizure for Mom - 2 minutes, severity 3."
```

### Report Request
```
User: "Alexa, ask Care Log to send last week's report"
Alexa: "I'll send last week's report to your email with a secure link. It includes 12 entries for Mom and 8 entries for Dad."
```

### Correction
```
User: "Alexa, tell Care Log delete last entry"
Alexa: "Are you sure you want to delete the seizure entry for Mom?"
User: "Yes"
Alexa: "Deleted."
```

### Email Setup
```
User: "Alexa, tell Care Log set my email to john@example.com"
Alexa: "I'll send a verification code to john@example.com. Check your inbox and tell me the 6-digit code."
[User receives email with code 847291]
User: "Alexa, tell Care Log my code is 8 4 7 2 9 1"
Alexa: "Email verified. Reports will be sent to john@example.com."
```

### First-Run Setup
```
User: "Alexa, open Care Log"
Alexa: "Welcome to Care Log. Let's get you set up. What's the name of the first person you'll be logging for?"
User: "Mom"
Alexa: "Got it, I've added Mom. What email should I send reports to?"
User: "john@example.com"
Alexa: "I'll send a verification code to john@example.com. Check your inbox and tell me the code when you're ready."
[Later]
User: "Alexa, tell Care Log my code is 8 4 7 2 9 1"
Alexa: "You're all set. You can start logging by saying things like 'Mom's blood pressure is 120 over 80'. Say 'help' anytime to learn more."
```

---

## Accessibility

- Relies on Alexa's built-in accessibility features
- No custom accessibility implementations for MVP

---

## Open Questions for Implementation

1. **Keyword List:** What predefined symptom keywords to include? Suggested starting list:
   - Pain-related: pain, ache, sore, hurt, cramp, stiff
   - GI: nausea, vomiting, diarrhea, constipation, bloating
   - Respiratory: cough, wheeze, congestion, short of breath
   - Neurological: dizzy, headache, confused, foggy
   - General: tired, weak, fever, chills, swelling

2. **App Card Form Hosting (Future):** When ready, S3 static site vs Lambda-backed forms?

## Implementation Requirements (from Codex Review)

### Must Have Before Implementation

1. **Alexa Interaction Model:** Define intents, slots, slot types, and sample utterances. Include specialized slots for vitals, dates/times, person names, and email addresses.

2. **Person Identity:** Use `personId` (UUID) as stable identifier, with display name + aliases. Prevents issues with renames and case sensitivity ("Mom" vs "mom").

3. **DynamoDB GSI:** Add Global Secondary Index for `personId` + `parsedTimestamp` to enable efficient queries for reports and "last entry for Mom".

4. **Async Report Generation:** Use SQS/Step Functions with Alexa progressive response to avoid Lambda timeout issues during PDF generation.

5. **PHI Logging Fix:** Do NOT log full entry data to CloudWatch on write failures. Use redacted logs with error IDs only. Store failed entries in a secure recovery table instead.

6. **GDPR Data Export:** Add JSON/CSV export option for data portability (PDF alone doesn't meet GDPR requirements).

### Clarifications Needed

| Issue | Resolution |
|-------|------------|
| One-shot follow-up prompts | One-shot that needs clarification opens a session (this is acceptable) |
| Fuzzy time ranges | Store anchor time (e.g., 9am for "this morning") + `timePrecision: "period"` flag |
| Email at setup | Make optional - allow logging without email configured |
| Verification policy | Max 3 attempts, 10-min cooldown, 15-min code expiry |
| Delete scope | "Delete last entry" = last entry for current person in session |
| Immediate deletion | User-requested deletion is immediate (not TTL-based) |

## Resolved Design Decisions

| Question | Resolution |
|----------|------------|
| Account linking required? | No - try Alexa permissions first, fallback to voice verification |
| How is household ID derived? | SHA-256 hash of Alexa user ID |
| Threshold defaults? | Medical standard ranges defined in spec |
| Config without web forms? | Voice-based setup commands |
| Timezone source? | Alexa Device Settings API |
| TTL vs report conflict? | Minimum 30-day retention, warn if data deleted |
| Write failure handling? | Session retry + CloudWatch logging for recovery |
| Report delivery security? | S3 signed URLs (24hr expiry) instead of email attachments |
| One-shot confirmation? | Brief but always includes parsed values for verification |
| High-severity event attribution? | Falls/seizures require explicit name confirmation |
| Medical device disclaimer? | Required at first-run, in reports, and with threshold warnings |
| GDPR/CCPA compliance? | "Delete all my data" and per-person deletion commands |
| Person identity stability? | Use UUID `personId` as key; name is mutable display field (Codex) |
| Query efficiency? | GSI on `personId` + `parsedTimestamp` for reports (Codex) |
| PHI in logs? | Redact - use error IDs only, no full entry data in CloudWatch (Codex) |
| Data export format? | JSON/CSV for GDPR portability, PDF for readability (Codex) |
