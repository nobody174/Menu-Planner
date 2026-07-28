# MenuPlanner Survey System — Architecture & Implementation Guide

**Version:** 1.0
**Created:** 2026-07-08
**Status:** Pre-implementation design phase
**Author:** Claude Coworker / Jørgen

---

## Executive Summary

This document describes the **Survey System v1** for MenuPlanner.no — a production-grade, modular survey engine that can scale to support multiple surveys over time (pricing feedback, NPS, feature voting, etc.).

**First survey:** "Pris Feedback" — gathering user feedback on 69 kr/mnd pricing tier.

---

## 1. Architecture Overview

### High-Level Data Flow

```
User (App)
  ↓
Modal (base.html)
  ↓
Backend API (/api/survey-response)
  ↓
Database (surveys, responses)
  ↓
Admin Dashboard (/admin/surveys)
  ↓
Statistics & Export (Charts, CSV)
```

### Key Design Principles

1. **Semi-anonymous responses:** User_id is stored (enables follow-up) but hidden in UI (feels anonymous to users)
2. **Modular question system:** Support multiple question types (radio, checkbox, text) without DB redesign
3. **Admin-only dashboard:** Secured with `is_admin` check
4. **Reusable architecture:** Same system powers all future surveys
5. **Production-ready:** Indexes, caching, audit trails, error handling

---

## 2. Database Schema

### Tables

#### `surveys`
```sql
CREATE TABLE surveys (
  id VARCHAR(36) PRIMARY KEY,
  name VARCHAR(255) NOT NULL,           -- "Pris Feedback"
  description TEXT,                      -- Optional description
  enabled BOOLEAN DEFAULT false,          -- On/off toggle
  target_users VARCHAR(50),               -- "all" | "premium" | "random_10pct"
  created_at DATETIME DEFAULT NOW(),
  started_at DATETIME,
  ends_at DATETIME,
  created_by_user_id VARCHAR(36)         -- Admin who created it
);
```

#### `survey_questions`
```sql
CREATE TABLE survey_questions (
  id VARCHAR(36) PRIMARY KEY,
  survey_id VARCHAR(36) NOT NULL,
  question_text TEXT NOT NULL,           -- "Ville du betalt 69 kr/mnd?"
  question_type VARCHAR(50),              -- "radio" | "checkbox" | "text" | "rating"
  required BOOLEAN DEFAULT true,
  display_order INTEGER,
  FOREIGN KEY (survey_id) REFERENCES surveys(id)
);
```

#### `survey_options` (for radio/checkbox questions)
```sql
CREATE TABLE survey_options (
  id VARCHAR(36) PRIMARY KEY,
  question_id VARCHAR(36) NOT NULL,
  label VARCHAR(255),                    -- "Ja" | "Kanskje" | "Nei"
  display_order INTEGER,
  FOREIGN KEY (question_id) REFERENCES survey_questions(id)
);
```

#### `survey_responses` (Semi-anonymous)
```sql
CREATE TABLE survey_responses (
  id VARCHAR(36) PRIMARY KEY,
  survey_id VARCHAR(36) NOT NULL,
  household_id VARCHAR(36) NOT NULL,    -- User identifier (encrypted or hashed for privacy)
  question_id VARCHAR(36) NOT NULL,
  answer_value VARCHAR(255),             -- The actual answer
  answer_text TEXT,                      -- For text questions
  responded_at DATETIME DEFAULT NOW(),
  ip_hash VARCHAR(64),                   -- For duplicate detection
  FOREIGN KEY (survey_id) REFERENCES surveys(id),
  FOREIGN KEY (question_id) REFERENCES survey_questions(id),
  UNIQUE (survey_id, household_id, question_id)
);
```

### Indexes (Performance)
```sql
CREATE INDEX idx_survey_responses_survey_id ON survey_responses(survey_id);
CREATE INDEX idx_survey_responses_responded_at ON survey_responses(responded_at);
CREATE INDEX idx_surveys_enabled ON surveys(enabled);
```

---

## 3. API Specification

### User Endpoints

#### `GET /api/my-surveys`
**Purpose:** Fetch surveys pending for current user
**Auth:** Required (session)
**Response:**
```json
{
  "surveys": [
    {
      "id": "survey-1",
      "name": "Pris Feedback",
      "description": "Help us with pricing feedback",
      "questions": [
        {
          "id": "q1",
          "question_text": "Ville du betalt 69 kr/mnd for denne appen?",
          "question_type": "radio",
          "required": true,
          "options": [
            {"id": "opt1", "label": "Ja"},
            {"id": "opt2", "label": "Kanskje"},
            {"id": "opt3", "label": "Nei"}
          ]
        },
        {
          "id": "q2",
          "question_text": "Kommentarer?",
          "question_type": "text",
          "required": false
        }
      ]
    }
  ]
}
```

#### `POST /api/survey-response`
**Purpose:** Submit survey response
**Auth:** Required (session)
**Body:**
```json
{
  "survey_id": "survey-1",
  "responses": [
    {"question_id": "q1", "answer_value": "ja"},
    {"question_id": "q2", "answer_text": "Trygt å teste først på 49 kr!"}
  ]
}
```
**Response:**
```json
{
  "success": true,
  "message": "Takk for dine svar!"
}
```

### Admin Endpoints

#### `GET /api/admin/surveys`
**Purpose:** List all surveys with stats
**Auth:** is_admin only
**Response:**
```json
{
  "surveys": [
    {
      "id": "survey-1",
      "name": "Pris Feedback",
      "enabled": true,
      "total_responses": 87,
      "response_rate": 7,
      "created_at": "2026-07-08T10:00:00Z",
      "ends_at": "2026-07-22T23:59:59Z"
    }
  ]
}
```

#### `GET /api/admin/surveys/{survey_id}/stats`
**Purpose:** Detailed statistics for a survey
**Auth:** is_admin only
**Response:**
```json
{
  "survey_id": "survey-1",
  "name": "Pris Feedback",
  "total_responses": 87,
  "response_rate": "7%",
  "questions": [
    {
      "question_id": "q1",
      "question_text": "Ville du betalt 69 kr/mnd?",
      "type": "radio",
      "responses": [
        {"label": "Ja", "count": 52, "percentage": 60},
        {"label": "Kanskje", "count": 28, "percentage": 32},
        {"label": "Nei", "count": 7, "percentage": 8}
      ]
    },
    {
      "question_id": "q2",
      "question_text": "Kommentarer?",
      "type": "text",
      "response_count": 24,
      "sample_responses": [
        "Trygt å teste først på 49 kr!",
        "Altfor dyr",
        "..."
      ]
    }
  ]
}
```

#### `PUT /api/admin/surveys/{survey_id}`
**Purpose:** Toggle survey enabled/disabled
**Auth:** is_admin only
**Body:**
```json
{
  "enabled": false
}
```

#### `GET /api/admin/surveys/{survey_id}/export`
**Purpose:** Export responses as CSV
**Auth:** is_admin only
**Response:** CSV file download
```
survey_id,question_id,answer,responded_at
survey-1,q1,ja,2026-07-08T10:15:00Z
survey-1,q2,"Trygt å teste først på 49 kr!",2026-07-08T10:16:00Z
...
```

---

## 4. Frontend: Survey Modal

### Location
`frontend/templates/base.html`

### Features
- **Automatic display:** Fetches `/api/my-surveys` on page load
- **Question rendering:** Dynamically renders radio/checkbox/text fields
- **Dismiss with reminder:** Users can X-close; reminder icon appears in navbar
- **localStorage tracking:** Remembers "show me later" state per survey
- **Mobile-responsive:** Works on all screen sizes
- **Accessibility:** Proper ARIA labels, keyboard navigation

### User Flow
1. User loads app → Modal checks `/api/my-surveys`
2. If pending surveys exist → Modal appears
3. User fills responses OR clicks X to dismiss
4. If dismissed → Reminder icon 🔔 appears in navbar
5. User can click reminder or dismiss again
6. When submitted → "Takk for dine svar!" confirmation

---

## 5. Admin Dashboard

### Location
`frontend/templates/admin/surveys.html`
`frontend/static/js/admin/surveys.js`

### Components

#### Survey List (Left sidebar)
- List all surveys
- Show: name, response count, status (active/disabled), end date
- Click to select and view details

#### Stats Card (Top)
- Total responses: "87 / 1,240" (7%)
- Response rate percentage
- Time since launch
- Status badge (Enabled/Disabled)
- Toggle button to enable/disable

#### Charts (Center)
- **Pie chart:** For radio/checkbox questions
- **Bar chart:** For text response length analysis
- **Line chart:** Response rate over time

#### Text Responses (Right side)
- Sample comments with upvote counts
- "View all" link to full comment list
- Search/filter comments

#### Action Buttons
- 📥 **Export CSV:** Download all responses
- 📋 **View Responses:** Table view with filters
- ⚙️ **Edit Survey:** Change questions (future)
- 📅 **Reschedule:** Extend end date (future)
- 🗑️ **Disable:** Turn off survey

#### Filters
- Date range filter
- Response type filter (complete/incomplete)
- Search in comments

---

## 6. Security Design

### Authentication & Authorization
- User endpoints: Require `session['user_id']` (logged-in users)
- Admin endpoints: Require `is_admin` flag in database
- API tokens: None (session-based is sufficient for now)

### Data Privacy
- **Semi-anonymous:** household_id stored but NOT displayed in UI
- **User cannot see others' responses**
- **Admin can follow up:** Can identify user by household_id if needed
- **No email/personal data exported:** CSV export contains only responses

### SQL Injection Prevention
- Use SQLAlchemy ORM (parameterized queries)
- All user input validated server-side

### Rate Limiting
- POST /api/survey-response: Max 1 response per user per survey (DB UNIQUE constraint)
- No response spam possible due to household_id uniqueness

---

## 7. Implementation Roadmap

### Phase 1: MVP (Current Sprint)
- [x] Database schema (4 tables)
- [ ] Backend API routes (6 endpoints)
- [ ] Survey modal (base.html + JS)
- [ ] Admin dashboard (basic stats + pie chart)
- [ ] Seed "Pris Feedback" survey
- [ ] End-to-end testing

### Phase 2: Polish (Next Sprint)
- [ ] Multiple chart types (bar, line)
- [ ] Advanced filters in admin dashboard
- [ ] CSV export with formatting
- [ ] Email notifications to admin (new responses)
- [ ] Mobile-optimized modal

### Phase 3: Future Expansion
- [ ] Survey creation UI (instead of hardcoding)
- [ ] Scheduled surveys with auto-launch
- [ ] Segmented targeting (premium users only, new users, etc.)
- [ ] A/B testing (show variant A to 50% of users, variant B to 50%)
- [ ] Public survey links (share with friends)
- [ ] Multilingual surveys
- [ ] NPS integration
- [ ] Feature voting

---

## 8. First Survey: "Pris Feedback"

### Configuration
```python
# In database seed or migration
survey = Survey(
    id="pris-feedback-v1",
    name="Pris Feedback",
    description="Hva synes du om prisen på 69 kr/mnd?",
    enabled=True,
    target_users="all",
    created_at=datetime.now(),
    starts_at=datetime(2026, 7, 8),
    ends_at=datetime(2026, 7, 22)
)

# Question 1: Radio choice
q1 = SurveyQuestion(
    survey_id="pris-feedback-v1",
    question_text="Ville du betalt 69 kr/mnd for denne appen?",
    question_type="radio",
    required=True,
    display_order=1
)

# Options for Q1
SurveyOption(question_id=q1.id, label="Ja", display_order=1)
SurveyOption(question_id=q1.id, label="Kanskje", display_order=2)
SurveyOption(question_id=q1.id, label="Nei", display_order=3)

# Question 2: Free text
q2 = SurveyQuestion(
    survey_id="pris-feedback-v1",
    question_text="Kommentarer?",
    question_type="text",
    required=False,
    display_order=2
)
```

### Expected Outcomes
- **Target:** 10% response rate (124 responses from 1,240 users)
- **Success:** 70%+ saying "Ja" or "Kanskje"
- **Feedback:** Identify pricing objections in comments
- **Timeline:** 1-2 weeks, then analyze and decide on tier structure

---

## 9. Testing Strategy

### Unit Tests
- API endpoint logic (response counting, filtering)
- Question type validation
- Permission checks (admin vs. user)

### Integration Tests
- Full survey flow: fetch → fill → submit → view in dashboard
- Multiple simultaneous responses
- CSV export correctness

### E2E Tests (Playwright)
- User fills survey in modal
- Survey appears in admin dashboard immediately
- Charts update correctly
- Export works

### Manual Testing Checklist
- [ ] Modal appears on first visit
- [ ] Dismissing shows reminder icon
- [ ] Completing hides modal
- [ ] Admin dashboard loads
- [ ] Charts render correctly
- [ ] Export CSV works
- [ ] Mobile: modal is readable on small screens
- [ ] Accessibility: keyboard navigation works
- [ ] Rate limiting: can't submit twice

---

## 10. File Structure

```
MenuPlanner/
├── database/
│   ├── models.py              (← Add Survey, SurveyQuestion, etc.)
│   └── database.py
├── deployment/
│   ├── app_core.py
│   ├── flask_app.py
│   └── routes/
│       └── surveys.py         (← NEW: All survey endpoints)
├── alembic/
│   └── versions/
│       └── xxxxx_add_survey_tables.py  (← NEW: Migration)
├── frontend/
│   ├── templates/
│   │   ├── base.html          (← Update: Add survey modal)
│   │   └── admin/
│   │       └── surveys.html   (← NEW: Admin dashboard)
│   └── static/
│       └── js/
│           ├── survey-modal.js (← NEW: Modal logic)
│           └── admin/
│               └── surveys.js  (← NEW: Dashboard logic)
└── SURVEY_SYSTEM.md           (← This file)
```

---

## 11. Configuration & Environment

### .env variables
```bash
# Optional future use:
SURVEY_ENABLED=true
SURVEY_RESPONSE_EMAIL=dev@example.com  # Email for new responses
```

### Feature flags (if used)
```python
FEATURE_FLAGS = {
    "surveys_enabled": True,
    "survey_creation_ui": False,  # Future
}
```

---

## 12. Monitoring & Logging

### What to log
- Survey creation/modification (admin action)
- Response submission (success/error)
- Admin dashboard views
- Exports

### Metrics to track
- Response count over time
- Response rate %
- User drop-off (dismissed vs. completed)
- Time-to-response (how quickly users answer)

---

## 13. Future Enhancement Ideas

1. **Conditional logic:** Show Q2 only if Q1 answer is "Nei"
2. **Survey scheduling:** Auto-disable after end date
3. **User segmentation:** "New users only" or "Premium tier only"
4. **Analytics dashboard:** Track survey performance over multiple campaigns
5. **Template library:** Save and reuse survey question sets
6. **Webhooks:** Notify external services when survey is completed
7. **Rewards:** Give bonus points/features for completing survey
8. **Public surveys:** Embed survey on public landing page

---

## 14. Rollback Plan

If something breaks:
1. Disable survey: `PUT /api/admin/surveys/{id}` with `enabled: false`
2. Modal won't show to new users
3. Existing responses preserved
4. Fix code, redeploy, re-enable

---

## References

- **MenuPlanner Database:** `database/models.py`
- **Flask Structure:** `deployment/app_core.py`
- **i18n System:** Existing translation system in base.html
- **UI Theme:** Existing CSS variables (--color-primary, etc.)

---

**Last Updated:** 2026-07-08
**Next Review:** After Phase 1 implementation
