# ApplyFlow Backend (Phase 1)

> **Find the right job. Apply with intelligence.**

FastAPI + MongoDB backend for **ApplyFlow**, an AI-powered job discovery, weighted matching, approval, and ethical application preparation platform. Designed to power the Phase 2 React + Vite + Tailwind frontend.

---

## Project Architecture

```text
backend/
├── app/
│   ├── main.py              # FastAPI app factory, CORS, lifespan, error handlers
│   ├── config.py            # Environment variable configuration
│   ├── database.py          # Lazy PyMongo client manager + index setup
│   ├── dependencies.py      # JWT auth dependency + standard response envelopes
│   ├── models/              # Pydantic v2 request/response schemas
│   │   ├── user.py
│   │   ├── profile.py
│   │   ├── resume.py
│   │   ├── job.py
│   │   ├── approval.py
│   │   └── application.py
│   ├── routes/              # Thin HTTP routers
│   │   ├── health.py
│   │   ├── auth.py
│   │   ├── profile.py
│   │   ├── resume.py
│   │   ├── jobs.py
│   │   ├── approvals.py
│   │   └── applications.py
│   ├── services/            # Business logic layer
│   │   ├── auth_service.py
│   │   ├── resume_service.py
│   │   ├── job_service.py
│   │   ├── matching_service.py
│   │   ├── ai_service.py
│   │   ├── approval_service.py
│   │   └── application_service.py
│   └── utils/               # Security, file parsing, deterministic scoring
│       ├── security.py
│       ├── file_parser.py
│       └── scoring.py
├── tests/                   # Automated pytest suite (no external keys needed)
│   ├── conftest.py
│   └── test_api.py
├── uploads/                 # Private uploaded resumes (git-ignored)
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Python 3.11+** (verified on Python 3.13)
- **MongoDB** (local Community Server or MongoDB Atlas URI)
- Optional: **Google Gemini API key** (backend works without it via deterministic scoring and template fallbacks)
- Optional: Public **Greenhouse** company board token(s) (backend falls back to clearly labeled `[DEMO]` jobs when unconfigured)

---

## Installation

```bash
cd backend
python -m venv .venv

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
```

---

## Environment Setup

Copy `.env.example` to `.env` and fill in your values:

```bash
# Windows (PowerShell)
Copy-Item .env.example .env
# macOS / Linux
cp .env.example .env
```

| Variable | Description | Default |
|---|---|---|
| `MONGODB_URI` | MongoDB connection string | `mongodb://localhost:27017` |
| `DATABASE_NAME` | Target MongoDB database name | `applyflow` |
| `JWT_SECRET` | Secret key for signing JWT tokens (set a strong random value!) | Ephemeral runtime secret if unset |
| `JWT_ALGORITHM` | JWT signing algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT expiration time in minutes | `1440` |
| `GEMINI_API_KEY` | Optional Google Gemini API key | Empty (deterministic fallback) |
| `FRONTEND_URL` | Allowed CORS origin(s), comma-separated | `http://localhost:5173` |
| `MAX_UPLOAD_SIZE_MB` | Max resume upload size in MB | `5` |
| `GREENHOUSE_BOARDS` | Optional comma-separated Greenhouse board tokens (e.g. `stripe`) | Empty (demo fallback) |
| `GEMINI_MODEL` | Optional Gemini model identifier | `gemini-2.5-flash` |

### MongoDB Configuration

Ensure MongoDB is running locally (`mongodb://localhost:27017`) or supply a MongoDB Atlas SRV URI in `MONGODB_URI`. Indexes are created idempotently on first database access:

- `users.email` (unique)
- `profiles.user_id` (unique)
- `resumes.(user_id, uploaded_at)`
- `jobs.(source, external_job_id)` (unique)
- `job_matches.(user_id, job_id)` (unique)
- `approvals.(user_id, job_id)` (unique)
- `applications.(user_id, job_id)` (unique)

### Gemini API Configuration

Set `GEMINI_API_KEY` in `.env` to enable:
1. AI-enhanced resume skill extraction (merges with deterministic keyword extraction).
2. Refined match explanations and eligibility notes (clamped within ±10 pts of the deterministic score).
3. Tailored resume & cover letter drafting grounded strictly in user-provided data.

When `GEMINI_API_KEY` is blank or unavailable, the backend gracefully uses deterministic keyword extraction, weighted Python scoring, and safe template generation.

---

## Starting the Backend

```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Interactive Swagger documentation: [http://localhost:8000/docs](http://localhost:8000/docs)
ReDoc documentation: [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

## Deterministic Matching Score Formula (0–100)

Implemented in [`app/utils/scoring.py`](app/utils/scoring.py):

| Factor | Weight | Logic |
|---|---|---|
| Skills match | **50 pts** | Union of `profile.skills` + extracted resume skills vs job required skills |
| Experience compatibility | **20 pts** | Compares `profile.experience_years` against minimum years parsed from job text |
| Role alignment | **15 pts** | Substring / token overlap between `preferred_roles` and `job.title` |
| Location fit | **6 pts** | Matches preferred locations and `Remote` roles |
| Employment type fit | **4 pts** | Matches preferred vs job `employment_type` |
| Education alignment | **5 pts** | Compares degree level against requirements and emits warnings if needed |

---

## Response Format

Success:
```json
{
  "success": true,
  "message": "Profile retrieved successfully",
  "data": {}
}
```

Error:
```json
{
  "success": false,
  "message": "Conflict",
  "detail": "An account with this email already exists."
}
```

---

## API Endpoints

### Health
- `GET /` — API welcome & tagline
- `GET /health` — Backend status, database connectivity, AI mode, and job source config

### Authentication
- `POST /auth/register` — Register user (hashes password with bcrypt, returns JWT)
- `POST /auth/login` — Authenticate and receive JWT Bearer token
- `GET /auth/me` *(auth)* — Return authenticated user info

### Profile
- `GET /profile` *(auth)* — Fetch user profile
- `POST /profile` *(auth)* — Create user profile
- `PUT /profile` *(auth)* — Update user profile

### Resume
- `POST /resume/upload` *(auth)* — Upload PDF/DOCX (≤ 5 MB), extract text & skills
- `GET /resume` *(auth)* — List user's uploaded resumes (never exposes file paths)
- `DELETE /resume/{resume_id}` *(auth)* — Delete user's resume

### Jobs & Matching
- `GET /jobs` — Search & filter jobs (`role`, `location`, `employment_type`, `source`, `limit`, `skip`)
- `GET /jobs/matched` *(auth)* — Score, persist, and rank recommended jobs for user
- `POST /jobs/sync` *(auth)* — Sync public Greenhouse boards (falls back to `[DEMO]` jobs if unconfigured)
- `GET /jobs/{job_id}` — Single job detail

### Approvals
- `POST /approvals/{job_id}` *(auth)* — Record `approved` or `rejected` decision (no duplicates; never auto-applies)
- `GET /approvals` *(auth)* — List user's approval history

### Applications
- `POST /applications/prepare/{job_id}` *(auth)* — Prepare tailored resume & cover letter for an **approved** job
- `GET /applications` *(auth)* — List user's prepared/tracked applications
- `GET /applications/{application_id}` *(auth)* — Get single application detail
- `PATCH /applications/{application_id}/status` *(auth)* — Update status (`Prepared`, `Ready for Review`, `Submitted`, `Interview`, `Rejected`, `Withdrawn`)

---

## Example Requests

### Register
```bash
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{"name":"Alex Morgan","email":"alex@example.com","password":"StrongPass123!"}'
```

### Sync Jobs (Demo Fallback)
```bash
curl -X POST http://localhost:8000/jobs/sync \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{}'
```

### Approve Job & Prepare Application
```bash
curl -X POST http://localhost:8000/approvals/<JOB_ID> \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"status":"approved"}'

curl -X POST http://localhost:8000/applications/prepare/<JOB_ID> \
  -H "Authorization: Bearer <TOKEN>"
```

---

## Running Tests

Tests use `mongomock` and mocked HTTP clients — no MongoDB instance, Gemini key, or Greenhouse access required:

```bash
cd backend
pytest -v
```

---

## Ethical & Safety Guarantees

- Passwords are always hashed with `bcrypt` (never stored in plain text).
- Uploaded resumes are stored privately under opaque UUID filenames and local paths are never returned by the API.
- Tailored resumes and cover letters strictly rely on the user's real profile and resume — never fabricating credentials, companies, or metrics.
- ApplyFlow never scrapes prohibited websites and never bypasses employer submission processes; users review and submit applications themselves.
