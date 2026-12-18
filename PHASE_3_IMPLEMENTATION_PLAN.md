# ApplyFlow — Phase 3 Implementation Plan: Autonomous AI Job Application Agent

**Status:** Architecture Audit & Blueprint (No code modified yet)  
**Date:** 2026-12-19  
**Baseline Stack:** React + Vite + TypeScript (`frontend/`), FastAPI + PyMongo (`backend/`), MongoDB Atlas (`applyflow`), JWT (`HS256`), PyMuPDF / `python-docx`, optional Google Gemini API.

---

## Executive Summary

ApplyFlow already has a verified, modular Phase 1 backend and Phase 2 frontend covering authentication, profile management, private PDF/DOCX resume parsing, manual Greenhouse job sync (with clearly labeled `[DEMO]` fallback), deterministic weighted matching (with optional Gemini enrichment), approval recording, template/Gemini application preparation, and manual status tracking.

Phase 3 upgrades ApplyFlow from a **reactive preparation assistant** into a **controlled, approval-triggered autonomous application engine**—without introducing unnecessary infrastructure (no Kafka, Redis clusters, or Kubernetes required). Background scheduling and durable execution queues can run safely on **MongoDB Atlas + a lightweight Python worker process (`APScheduler` + atomic job claiming)** alongside the existing FastAPI API.

### Non-Negotiable Safeguards
- **Verified Submissions Only:** Never set status to `Submitted` without verifiable confirmation (confirmation URL/DOM text/reference ID for browser submissions, or Gmail API `message_id` / `thread_id` for authorized email applications).
- **No Bypassing Controls:** Never bypass CAPTCHA, OTP/2FA, anti-bot checks, login walls, or employer restrictions. Always pause execution with status `Needs User Action`.
- **Pause for Sensitive / Missing Data:** Stop before submitting whenever required fields are missing or legal declarations, EEO/demographic questions, visa/sponsorship status, background disclosures, or compensation commitments are encountered.
- **Demo Isolation:** `[DEMO]` jobs (`is_demo: true`) must **never** be dispatched to Playwright or Gmail execution workers.
- **Honest Scoring:** Match scores remain deterministic suitability indicators (0–100), **never** framed as guaranteed hiring probabilities.

---

## A. Existing Functionality That Can Be Reused

| Layer | Existing File / Component | Reusable Capability |
|---|---|---|
| Config & Env | `backend/app/config.py` | Typed `Settings` loader using `python-dotenv`, lazy secrets pattern, CORS parsing, upload dir setup. |
| Database | `backend/app/database.py` | `DatabaseManager` with lazy MongoClient, `ensure_indexes()` idempotent setup, and `check_connection()`. |
| Auth & Security | `backend/app/dependencies.py`, `backend/app/utils/security.py` | `get_current_user` Bearer JWT dependency, `bcrypt` hashing, `parse_object_id`, standard `success_response` / `error_response` envelopes. |
| Profile & Resume | `backend/app/routes/profile.py`, `backend/app/services/resume_service.py`, `backend/app/utils/file_parser.py` | User-scoped profile storage, private UUID-named resume storage (`backend/uploads/`), PyMuPDF / `python-docx` parsing, keyword skill extraction. |
| Job Discovery | `backend/app/services/job_service.py` | Greenhouse public boards fetch (`_fetch_greenhouse_board`), HTML stripping (`_strip_html`), `_upsert_jobs()` with unique `(source, external_job_id)` index, demo fallback labeling (`is_demo`). |
| Matching | `backend/app/utils/scoring.py`, `backend/app/services/matching_service.py` | Deterministic weighted 0–100 scoring (`skills` 50, `experience` 20, `role_alignment` 15, `location` 6, `employment_type` 4, `education` 5), matched/missing skills, eligibility warnings, `job_matches` upsert. |
| AI / Drafting | `backend/app/services/ai_service.py` | Optional Gemini integration with strict anti-hallucination prompt rules and deterministic template fallbacks. |
| Approvals & Apps | `backend/app/services/approval_service.py`, `backend/app/services/application_service.py` | Duplicate-safe approval recording (`uniq_approval_user_job`), pre-approval guard, draft preparation (`tailored_resume`, `cover_letter`), and status tracking. |
| Frontend Shell | `frontend/src/layouts/AppLayout.tsx`, `frontend/src/services/api.ts`, `frontend/src/pages/ApprovalsPage.tsx`, `frontend/src/pages/ApplicationsPage.tsx`, `frontend/src/pages/DashboardPage.tsx` | Talentry-inspired `#EEF1F6` / `#FFFFFF` / `#111111` design system, centralized Axios client with interceptors, toast notifications, approval queue UI, and application materials viewer. |

---

## B. Missing Functionality Required for Phase 3

1. **Scheduled Discovery Engine:** No periodic background sync exists; jobs currently sync only via manual `POST /jobs/sync`.
2. **Additional Job Sources:** Only Greenhouse is implemented; **Lever** public postings API (`https://api.lever.co/v0/postings/{company}?mode=json`) and extensible adapter registry are missing.
3. **New-Job Change Detection & Lifecycle:** `_upsert_jobs` does not record `first_seen_at`, `last_seen_at`, `content_hash`, `is_new`, or `is_active` (for closed/removed listings).
4. **Hard Eligibility Gates & Priority Ranking:** `scoring.py` produces warnings but does not distinguish **hard disqualifiers** (e.g., mandatory work authorization, required location restriction, minimum degree/experience cutoff) from soft preferences, nor compute a priority tier (`High`, `Medium`, `Low`) factoring freshness.
5. **User Answer Bank & Automation Preferences:** Profile lacks reusable application fields (phone, LinkedIn/GitHub/portfolio URLs, city/country, work authorization, sponsorship requirement, notice period, relocation willingness, email-application opt-in, Playwright auto-fill authorization).
6. **Notifications System:** No `notifications` collection, unread counter endpoint, bell dropdown, or email/in-app alert dispatch for new high-priority matches or paused executions.
7. **Durable Execution Queue & State Machine:** Approvals do not enqueue background execution tasks. No worker exists to process queued runs safely with retries, leases, and pause/resume.
8. **Playwright Automation Worker:** No browser automation adapter exists for Greenhouse/Lever application forms, resume file attachment, field validation, pause-on-CAPTCHA/OTP/EEO detection, or screenshot/confirmation capture.
9. **Authorized Gmail OAuth Integration:** No OAuth 2.0 flow, encrypted token storage, scope verification, or Gmail API send + reply/bounce tracking exists.
10. **Submission Verification & Audit Trail:** `applications.status` is currently manually mutable to `Submitted` without an immutable execution audit log, confirmation evidence, or failure diagnostics.

---

## C. Database Schema Changes and New Collections

All changes are **additive** so existing MongoDB Atlas documents remain 100% valid.

### Existing Collections (Additive Fields Only)

1. **`jobs`**
   - Add: `first_seen_at` (datetime), `last_seen_at` (datetime), `is_active` (bool, default `true`), `content_hash` (SHA-256 of normalized title/description/location/requirements), `application_channel` (`"ats_form" | "email" | "external_portal" | "demo"`), `application_email` (string | null), `ats_type` (`"greenhouse" | "lever" | "none"`).
   - Add index: `(is_active, first_seen_at DESC)`.

2. **`profiles`**
   - Add optional `automation_preferences`:
     - `auto_prepare_on_approve` (bool, default `true`)
     - `auto_execute_on_approve` (bool, default `false` — **explicit opt-in required**)
     - `min_match_score_to_notify` (float, default `70.0`)
     - `allowed_channels` (list: `["ats_form", "email"]`)
   - Add optional `contact_details` & `eligibility_answers`:
     - `phone`, `linkedin_url`, `github_url`, `portfolio_url`, `city`, `country`, `work_authorized_regions` (list), `requires_sponsorship` (bool | null), `notice_period`, `willing_to_relocate` (bool | null).

3. **`job_matches`**
   - Add: `hard_eligibility_passed` (bool), `disqualifiers` (list[str]), `priority_tier` (`"high" | "medium" | "low"`), `priority_score` (float, combines match score + freshness + eligibility), `is_notified` (bool).

4. **`approvals`**
   - Add: `execution_mode` (`"prepare_only" | "auto_apply_authorized"`), `authorized_channel` (`"ats_form" | "email" | "none"`), `authorized_at` (datetime | null), `policy_version` (string).

5. **`applications`**
   - Expand statuses: `Prepared`, `Ready for Review`, `Queued`, `Running`, `Needs User Action`, `Submitted`, `Interview`, `Rejected`, `Withdrawn`, `Failed`.
   - Add: `submission_channel` (`"manual" | "ats_form" | "email"`), `submission_verified` (bool, default `false`), `confirmation_reference` (string | null), `confirmation_url` (string | null), `confirmation_message_id` (string | null), `submitted_at` (datetime | null), `last_error` (string | null), `pending_questions` (list[dict]), `outcome_notes` (string).

### New Collections

1. **`job_sources`** — Configurable boards/endpoints (no code deploy needed to add companies).
   - Fields: `_id`, `source_type` (`"greenhouse" | "lever"`), `identifier` (board/company slug), `company_name`, `enabled` (bool), `poll_interval_minutes` (int), `last_polled_at`, `last_status`, `consecutive_failures` (int), `created_at`.
   - Unique index: `(source_type, identifier)`.

2. **`sync_runs`** — Observability log for scheduled and manual discovery cycles.
   - Fields: `_id`, `trigger` (`"scheduled" | "manual"`), `started_at`, `finished_at`, `sources_checked`, `new_jobs_count`, `updated_jobs_count`, `deactivated_jobs_count`, `errors` (list).

3. **`notifications`** — User-scoped in-app alerts (and optional email digest tracking).
   - Fields: `_id`, `user_id`, `type` (`"new_high_match" | "approval_needed" | "action_required" | "application_submitted" | "application_failed" | "sync_issue"`), `title`, `message`, `job_id`, `application_id`, `read` (bool), `created_at`.
   - Index: `(user_id, read, created_at DESC)`.

4. **`execution_jobs`** — Durable MongoDB-backed task queue (replaces Redis/Celery for MVP).
   - Fields: `_id`, `user_id`, `application_id`, `job_id`, `task_type` (`"prepare_materials" | "playwright_submit" | "gmail_send"`), `status` (`"pending" | "claimed" | "paused" | "completed" | "failed" | "cancelled"`), `attempts` (int), `max_attempts` (int, default `2`), `locked_by` (worker id), `locked_until` (datetime), `pause_reason` (string | null), `payload` (dict), `created_at`, `updated_at`.
   - Indexes: `(status, locked_until, created_at ASC)` and unique partial index on active `(application_id, task_type)` to prevent double-submission.

5. **`execution_events`** — Immutable append-only audit trail per application run.
   - Fields: `_id`, `application_id`, `user_id`, `event_type` (`"queued" | "started" | "field_filled" | "resume_uploaded" | "paused" | "submitted_verified" | "failed" | "user_resumed"`), `message`, `metadata` (dict, **redacted of secrets**), `artifact_path` (opaque filename inside private artifacts dir, never exposed directly), `created_at`.
   - Index: `(application_id, created_at ASC)`.

6. **`oauth_connections`** — Encrypted Gmail OAuth credentials per user.
   - Fields: `_id`, `user_id`, `provider` (`"google_gmail"`), `email_address`, `scopes` (list[str]), `encrypted_refresh_token` (Fernet-encrypted ciphertext), `encrypted_access_token`, `token_expiry`, `connected_at`, `revoked_at`.
   - Unique index: `(user_id, provider)`.

---

## D. Scheduled Job Discovery Architecture

- **Mechanism:** Run **APScheduler (`AsyncIOScheduler` or `BackgroundScheduler`) inside a dedicated lightweight worker script** (`python -m app.worker`), **NOT** inside each Uvicorn `--reload` / multi-worker web process, so scheduled jobs never fire twice.
- **Cycle Steps:**
  1. Acquire a short distributed lock document in `sync_runs` (or a `scheduler_locks` key) with TTL.
  2. Read enabled sources from `job_sources` (falling back to `GREENHOUSE_BOARDS` / `LEVER_BOARDS` env vars).
  3. Fetch normalized listings per source with per-domain rate limits and exponential backoff.
  4. Upsert into `jobs`, compute `new_jobs` / `updated_jobs` / `deactivated_jobs`.
  5. For each active user with a profile/resume, match only newly inserted/updated jobs (`is_active: true`, `is_demo: false`).
  6. Emit notifications for matches meeting `min_match_score_to_notify` and passing hard eligibility.
- **Fallback:** If no live sources are configured or all fail, preserve existing demo fallback behavior for onboarding while clearly flagging `is_demo: true`. Never run demo jobs through scheduled auto-apply.

---

## E. Job Source Integrations (Adapter Pattern)

Introduce `backend/app/services/sources/`:
- `base.py`: Abstract `JobSourceAdapter` interface returning normalized `NormalizedJob` dicts (`external_job_id`, `title`, `company`, `location`, `description`, `requirements`, `employment_type`, `source`, `job_url`, `application_channel`, `application_email`, `ats_type`, `posted_at`).
- `greenhouse.py`: Extract existing `_fetch_greenhouse_board` logic from `job_service.py` (public JSON API: `https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true`). Set `ats_type="greenhouse"`, `application_channel="ats_form"`.
- `lever.py`: Public Lever postings API (`https://api.lever.co/v0/postings/{company}?mode=json`). Parse `id`, `text`, `categories.location`, `categories.commitment`, `descriptionPlain`, `lists` (requirements), `hostedUrl`, `applyUrl`, `createdAt`. Set `ats_type="lever"`, `application_channel="ats_form"`.
- **Optional Future Adapters (out of scope for initial Phase 3):** Ashby public board API, authorized email/RSS feeds. Do **not** scrape sites that prohibit automated access.

---

## F. New Job Detection & Duplicate Prevention

- **Primary Deduplication Key:** Existing unique compound index `(source, external_job_id)`.
- **Cross-Source Duplicate Detection:** Compute a normalized `dedup_fingerprint = sha256(lower(company) + "|" + lower(title) + "|" + lower(location_city))` to flag probable duplicates posted across multiple boards without blindly deleting distinct listings.
- **Content Change Tracking:** Store `content_hash` on each job.
  - Insert (new `(source, external_job_id)`) → set `first_seen_at = now`, `last_seen_at = now`, mark as newly discovered for matching & notifications.
  - Existing with same `content_hash` → update only `last_seen_at = now` (no re-notification).
  - Existing with changed `content_hash` → update fields and hash, re-score affected matches.
  - Not returned by an authoritative successful board poll → set `is_active = false` (do **not** delete, so historical approvals/applications remain intact).

---

## G. Improved Eligibility and Priority Ranking

Extend `backend/app/utils/scoring.py` (keeping the existing 0–100 score backward-compatible):

1. **Hard Eligibility Gate (`hard_eligibility_passed: bool`, `disqualifiers: list[str]`):**
   - Explicitly checks structured conflicts when present in both profile and job:
     - Required work authorization / sponsorship mismatch (e.g., job states "No sponsorship available" and user `requires_sponsorship == true`).
     - Mandatory on-site location mismatch (only when job explicitly forbids remote and user marks `willing_to_relocate == false`).
     - Mandatory degree or experience hard floor (when phrased as "must have" / "required minimum").
   - Unknown fields produce **warnings**, never false disqualifications.
2. **Priority Score (0–100, used for ordering notifications & Approval Centre):**
   - `0.75 * match_score`
   - `+ 15 * freshness_factor` (1.0 if < 24h old, 0.7 if < 3d, 0.4 if < 7d, 0.1 otherwise)
   - `+ 10 * eligibility_bonus` (10 if `hard_eligibility_passed` with zero warnings, 5 if warnings only, 0 if disqualified)
   - Map to `priority_tier`: `high` (≥ 75 and eligible), `medium` (55–74), `low` (< 55 or disqualified).
   - **Copy rule:** UI and notifications must describe scores as *"Profile suitability score"* — never *"chance of getting hired"*.

---

## H. Notification Architecture

- **Channels:**
  1. **In-App Notifications (Phase 3 Core):** Stored in `notifications`, polled cleanly by the existing top-bar bell icon in `AppLayout.tsx` (unread badge + dropdown drawer + mark-as-read).
  2. **Email Digest (Optional Extension):** Reuses SMTP or authorized Gmail sender (only with user opt-in) for critical events: new high-priority matches and `Needs User Action` pauses.
- **Event Triggers:**
  - `new_high_match`: New eligible live job ≥ user's `min_match_score_to_notify`.
  - `action_required`: Browser automation paused for CAPTCHA, OTP, login wall, missing required field, or legal/EEO question.
  - `application_submitted`: Verified submission confirmation captured.
  - `application_failed`: Exhausted retries or permanent error.
- **Deduplication:** One notification per `(user_id, type, job_id)` or `(user_id, type, application_id, pause_reason)`.

---

## I. Approval-Triggered Application Execution Architecture

Extend the existing approval flow **without breaking Phase 1/2 behavior**:

```mermaid
flowchart LR
    A["User clicks Approve"] --> B{"execution_mode"}
    B -->|"prepare_only (default)"| C["Existing flow: prepare draft"]
    B -->|"auto_apply_authorized"| D["Verify policy, real job, & non-duplicate"]
    D --> E["Create/update application -> Queued"]
    E --> F["Insert execution_jobs task"]
    F --> G["Worker claims task atomically"]
    G --> H{"Channel"}
    H -->|"ats_form"| I["Playwright Worker"]
    H -->|"email"| J["Gmail OAuth Sender"]
    I --> K{"Outcome"}
    J --> K
    K -->|"Confirmed"| L["Status: Submitted (verified=true)"]
    K -->|"CAPTCHA / OTP / Missing / EEO"| M["Status: Needs User Action + Notify"]
    K -->|"Error"| N["Retry or Status: Failed + Notify"]
```

- **Atomic Claiming:** Worker uses `db.execution_jobs.find_one_and_update({"status": "pending", ...}, {"$set": {"status": "claimed", "locked_by": worker_id, "locked_until": now + 5min}})`.
- **Idempotency:** Unique active partial index on `(application_id, task_type)` ensures an application is never submitted twice even if the worker restarts.
- **Pre-flight Gate:** Reject immediately if `job.is_demo == true`, `job.is_active == false`, or user's `auto_execute_on_approve` is not enabled.

---

## J. Playwright-Based Browser Automation Worker

Run in a separate worker process (`backend/app/worker/browser_worker.py`) using `playwright.async_api` (or sync API in dedicated thread) with **per-site adapters**:

- **Supported Initial Targets:**
  - `greenhouse_form.py`: Standard public Greenhouse application forms (`boards.greenhouse.io/...`).
  - `lever_form.py`: Standard public Lever application forms (`jobs.lever.co/.../apply`).
- **Execution Rules:**
  1. Launch headless Chromium in an isolated browser context per task (no shared cookies across users).
  2. Navigate to `job.job_url`, verify the posting is still open (not 404 / "no longer accepting applications").
  3. **Safety Detection Before Filling:** Scan for CAPTCHA widgets (reCAPTCHA, hCaptcha, Cloudflare Turnstile), OTP/2FA prompts, login walls, or rate-limit blocks. If detected → capture diagnostic screenshot, log `execution_events`, mark `Needs User Action`, **stop immediately**.
  4. **Field Mapping & Upload:** Fill standard contact fields from `profile.contact_details`, attach the user's real PDF/DOCX resume file from private `uploads/` (or generated tailored PDF if explicitly approved), and populate cover letter text if a cover letter field exists.
  5. **Pause on Sensitive / Unknown Required Fields:** Detect required custom questions covering EEO/demographics, disability/veteran status, criminal background, visa/sponsorship declarations, salary commitments, or legal attestations. If no pre-saved user answer exists → extract question labels into `applications.pending_questions`, mark `Needs User Action`, notify user to answer in UI and click **Resume**.
  6. **Final Submit & Verification:** Submit only when all required fields are filled and no blocker exists. Wait for confirmation banner/URL change/reference ID. Capture confirmation screenshot & extracted reference text. **Only if explicit confirmation is detected** set `status: "Submitted"` and `submission_verified: true`.

---

## K. Authorized Gmail OAuth Integration (Email Applications)

Only for jobs that explicitly specify an application email (`application_channel == "email"` and `application_email` present), and **only after explicit user OAuth authorization**.

- **OAuth 2.0 Flow:**
  - Use Google OAuth 2.0 with minimal scopes:
    - `https://www.googleapis.com/auth/gmail.send` (send authorized application emails)
    - `https://www.googleapis.com/auth/gmail.readonly` *(optional, only if user enables reply/confirmation tracking)*
    - `openid email` (identify connected sender address)
  - Use CSRF `state` token validated server-side and bound to `user_id`.
- **Token Security:** Encrypt refresh/access tokens at rest with **Fernet symmetric encryption** (`TOKEN_ENCRYPTION_KEY` env var). Never return tokens in any API response. Provide `POST /integrations/gmail/disconnect` to revoke & delete tokens.
- **Sending Workflow:**
  1. Build RFC 2822 MIME message (sender = user's connected Gmail, recipient = verified `application_email`, subject with job title + candidate name, body = approved cover letter, attachment = user's resume PDF/DOCX).
  2. Call Gmail API `users.messages.send`.
  3. Store returned `message_id` and `thread_id` as `confirmation_message_id` and set `submission_verified: true`, `status: "Submitted"`, `submitted_at: now`.
  4. Optional follow-up poller checks `thread_id` for employer replies or delivery bounces (`MAILER-DAEMON`).

---

## L. Submission Verification & Application Tracking

- **Strict Status Integrity:**
  - Manual user updates via `PATCH /applications/{id}/status` continue to work for user-submitted applications (with `submission_channel: "manual"`).
  - Automated worker updates **must** pass through a verification validator: transitioning to `Submitted` via automation requires non-empty `confirmation_reference`, `confirmation_url`, or `confirmation_message_id` **and** `submission_verified = true`.
- **Outcome Tracking:**
  - Store immutable `execution_events` timeline per application so the frontend can display every step (`Queued` → `Started` → `Resume uploaded` → `Needs User Action` or `Submitted (verified)`).
  - Surface verification evidence cleanly in `ApplicationsPage.tsx` (timestamp, channel, confirmation ID/message ID, and link to original posting).

---

## M. New API Endpoints Required

Keep all existing Phase 1 endpoints unchanged. Add:

### Job Sources & Scheduler Observability
- `GET /sources` *(auth)* — List configured sources and health.
- `POST /sources` *(auth)* — Add/enable a Greenhouse or Lever board.
- `PATCH /sources/{source_id}` *(auth)* — Enable/disable or update poll interval.
- `GET /sync-runs` *(auth)* — View recent scheduled/manual sync run logs.

### Notifications
- `GET /notifications` *(auth)* — List user notifications (`?unread_only=true`).
- `PATCH /notifications/{notification_id}/read` *(auth)* — Mark single notification read.
- `POST /notifications/read-all` *(auth)* — Mark all user notifications read.

### Automation Execution & Audit
- `POST /approvals/{job_id}` *(existing, extended)* — Optional body fields `execution_mode?: "prepare_only" | "auto_apply_authorized"`, `authorized_channel?: "ats_form" | "email"`.
- `POST /applications/{application_id}/execute` *(auth)* — Explicitly enqueue execution for an already-approved real job.
- `POST /applications/{application_id}/resume` *(auth)* — Supply answers to `pending_questions` and re-queue a `Needs User Action` application.
- `POST /applications/{application_id}/cancel` *(auth)* — Cancel a queued/paused execution job.
- `GET /applications/{application_id}/events` *(auth)* — Return immutable `execution_events` timeline.

### Gmail OAuth Integration
- `GET /integrations/gmail/connect` *(auth)* — Return Google OAuth consent URL with CSRF `state`.
- `GET /integrations/gmail/callback` — Exchange code, encrypt & store tokens, redirect to frontend `/settings`.
- `GET /integrations/gmail/status` *(auth)* — Return `{ connected, email_address, scopes }` (never tokens).
- `POST /integrations/gmail/disconnect` *(auth)* — Revoke & delete stored OAuth tokens.

---

## N. Security, Privacy, and User Authorization

1. **Encryption at Rest:** Encrypt Gmail OAuth tokens with Fernet (`TOKEN_ENCRYPTION_KEY`) in `oauth_connections`. Never log tokens, cookies, screenshots containing secrets, or full form payloads.
2. **Explicit Authorization Model:** Users opt into autonomous execution per policy (`auto_execute_on_approve: false` by default) and per job approval (`execution_mode`). No silent background submissions.
3. **Browser Sandboxing:** Isolated ephemeral Playwright contexts per execution; private screenshot storage with opaque UUID names (never exposed as raw filesystem paths); auto-delete sensitive diagnostic screenshots after retention window (e.g., 14 days).
4. **Input & Domain Allowlisting:** Validate job URLs against allowed ATS domains (`boards.greenhouse.io`, `job-boards.greenhouse.io`, `jobs.lever.co`) before launching Playwright to prevent SSRF/arbitrary navigation.
5. **Rate Limiting & Abuse Prevention:** Cap per-user daily automated executions (e.g., `MAX_AUTO_APPLIES_PER_DAY=10`) and enforce per-domain polite delays.

---

## O. Environment Variables and External Services Required

Add to `backend/.env.example` (keep all existing variables intact):

```env
# Phase 3: Job Discovery Sources & Scheduling
LEVER_BOARDS=
JOB_SYNC_INTERVAL_MINUTES=60
ENABLE_SCHEDULER=false

# Phase 3: Automation Worker & Guardrails
AUTOMATION_WORKER_ENABLED=false
MAX_AUTO_APPLIES_PER_DAY=10
PLAYWRIGHT_HEADLESS=true
SCREENSHOT_RETENTION_DAYS=14

# Phase 3: Token Encryption (generate via: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
TOKEN_ENCRYPTION_KEY=

# Phase 3: Google Gmail OAuth 2.0 (Optional — for authorized email applications)
GOOGLE_OAUTH_CLIENT_ID=
GOOGLE_OAUTH_CLIENT_SECRET=
GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8000/integrations/gmail/callback
```

**External Services (Optional / Incremental):**
- **Greenhouse & Lever public boards:** No API keys required.
- **Playwright Chromium:** Installed locally (`playwright install chromium`) for worker host.
- **Google Cloud Project (OAuth 2.0 Client):** Required only for Gmail email application sending.
- **Gemini API:** Remains optional; deterministic matching & drafting continue to work independently.

---

## Recommended Milestone-Based Implementation Order

Each milestone is small, independently testable, and keeps the existing Phase 1 + 2 app fully working:

| Milestone | Scope | Verification Gate |
|---|---|---|
| **M1 — Source Adapters & Change Detection** | Extract Greenhouse adapter, add Lever adapter, add `job_sources` & `sync_runs` collections, `content_hash` / `first_seen_at` / `is_active` tracking. | Unit tests with mocked Greenhouse & Lever responses; deduplication & closed-job deactivation tests pass. |
| **M2 — Hard Eligibility & Priority Ranking** | Extend `scoring.py` with `hard_eligibility_passed`, `disqualifiers`, `priority_score`, `priority_tier`; extend `profiles` with optional contact/eligibility fields. | Deterministic unit tests confirm eligibility gates, unknown-field warnings, and backward compatibility of existing 0–100 score. |
| **M3 — In-App Notifications & Scheduler** | Add `notifications` collection + routes, wire bell dropdown in `AppLayout.tsx`, add standalone `app/worker/scheduler.py` (APScheduler). | Trigger mocked sync cycle → verify new-match notification created once (no duplicates) and rendered in top bar. |
| **M4 — Durable Execution Queue & Audit Trail** | Add `execution_jobs`, `execution_events`, extended `approvals`/`applications` statuses, atomic worker claiming, and execute/resume/cancel/events APIs. | Test pre-approval guard, demo-job rejection, duplicate-claim protection, and immutable event logging. |
| **M5 — Gmail OAuth Integration** | Add Fernet encryption util, `oauth_connections`, connect/callback/status/disconnect routes, Settings UI card, and mocked Gmail send worker. | Test CSRF state validation, encrypted storage, mocked `messages.send`, and verified `message_id` confirmation. |
| **M6 — Playwright Worker (Greenhouse & Lever)** | Implement isolated Chromium worker, SSRF domain allowlist, CAPTCHA/OTP/EEO pause detector, resume upload, confirmation capture, and `Needs User Action` resume UI in `ApplicationsPage.tsx`. | Test against local fixture HTML forms simulating (a) clean submit, (b) CAPTCHA pause, (c) missing required/EEO question pause & resume. |
| **M7 — End-to-End Integration & Safety Audit** | Run full pytest suite, frontend build, manual QA pass covering pause/resume, cancellation, rate limits, and zero-credential fallback. | Update verification report; confirm zero fake submissions and zero exposed secrets. |
