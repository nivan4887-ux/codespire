# ApplyFlow

> **Find the right job. Apply with intelligence.**

ApplyFlow is an AI-powered job discovery, matching, approval, and application preparation platform.

- **Phase 1 (Complete):** FastAPI + MongoDB backend (`backend/`)
- **Phase 2 (Planned):** React + Vite + Tailwind frontend

## Quick Start (Backend)

```bash
cd backend
python -m venv .venv

# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
Copy-Item .env.example .env   # or: cp .env.example .env

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Then open Swagger UI at `http://localhost:8000/docs` or check health at `http://localhost:8000/health`.

## Running Automated Tests

```bash
cd backend
pytest -v
```

The test suite runs offline using `mongomock` and does not require a Gemini API key or live MongoDB server.

For full documentation, architecture, environment variables, and API examples, see [`backend/README.md`](backend/README.md).
