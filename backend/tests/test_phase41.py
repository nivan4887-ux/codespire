"""Regression tests for Phase 4.1: discovery prioritization, matching calibration, and diagnostics."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.config import get_settings
from app.services.sources.base import prioritize_and_limit_jobs
from app.utils.scoring import compute_deterministic_match, detect_role_category


def test_greenhouse_discovers_engineering_jobs_beyond_first_60(client):
    resp = client.post(
        "/auth/register",
        json={"name": "Discovery Tester", "email": "disc41@example.com", "password": "StrongPass123!"},
    )
    headers = {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}

    # Build 70 alphabetical sales jobs followed by 2 engineering jobs at indices 70 & 71
    raw_jobs = [
        {
            "id": i,
            "title": f"Account Executive {i:03d}",
            "location": {"name": "Remote"},
            "content": "<p>Enterprise sales role requiring strong communication.</p>",
            "absolute_url": f"https://boards.greenhouse.io/acme/jobs/{i}",
        }
        for i in range(70)
    ]
    raw_jobs.extend(
        [
            {
                "id": 9001,
                "title": "Junior Frontend Developer",
                "location": {"name": "Remote"},
                "content": "<p>Build React and TypeScript interfaces.</p>",
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/9001",
            },
            {
                "id": 9002,
                "title": "Full-Stack Developer",
                "location": {"name": "Remote"},
                "content": "<p>Python, FastAPI, React, MongoDB.</p>",
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/9002",
            },
        ]
    )

    selected, skipped = prioritize_and_limit_jobs(raw_jobs, title_key="title", max_items=10)
    assert skipped == 62
    selected_titles = [j["title"] for j in selected]
    assert "Junior Frontend Developer" in selected_titles
    assert "Full-Stack Developer" in selected_titles

    # Verify via /jobs/sync even with max_jobs_per_source capped at 60
    settings = get_settings()
    old_cap = settings.max_jobs_per_source
    settings.max_jobs_per_source = 60
    mock_response = MagicMock()
    mock_response.json.return_value = {"jobs": raw_jobs}
    mock_response.raise_for_status.return_value = None
    try:
        with patch("app.services.job_service.httpx.Client") as mock_cls:
            mock_cls.return_value.__enter__.return_value.get.return_value = mock_response
            sync_resp = client.post(
                "/jobs/sync",
                headers=headers,
                json={"boards": ["acme-cap"], "include_demo_fallback": False},
            )
            assert sync_resp.status_code == 200
            assert sync_resp.json()["data"]["inserted_count"] == 60
    finally:
        settings.max_jobs_per_source = old_cap

    jobs_found = client.get("/jobs", params={"role": "Frontend"}).json()["data"]["items"]
    assert len(jobs_found) == 1
    assert jobs_found[0]["title"] == "Junior Frontend Developer"


def test_matching_calibration_all_five_scenarios():
    # 1. Full-Stack candidate vs Full-Stack role -> High Priority
    fs_profile = {
        "full_name": "Alex Morgan",
        "education": "Undergraduate",
        "degree": "B.Tech Computer Science",
        "skills": ["Python", "FastAPI", "React", "TypeScript", "MongoDB"],
        "experience_years": 2,
        "preferred_roles": ["Full-Stack Developer"],
        "preferred_locations": ["Remote"],
        "employment_type": "Full-time",
    }
    fs_job = {
        "title": "Full-Stack Developer",
        "company": "WebCo",
        "location": "Remote",
        "description": "Build apps using Python, FastAPI, React, TypeScript, and MongoDB. 1+ years experience.",
        "requirements": ["Python", "FastAPI", "React", "TypeScript", "MongoDB"],
        "employment_type": "Full-time",
        "is_demo": False,
    }
    m1 = compute_deterministic_match(fs_profile, [], "", fs_job)
    assert m1["priority_tier"] == "High Priority"
    assert m1["match_score"] >= 85.0
    assert m1["category_mismatch"] is False

    # 2. Frontend candidate vs Frontend role -> High Priority
    fe_profile = {
        "full_name": "Sam Lee",
        "skills": ["React", "TypeScript", "JavaScript", "HTML", "CSS", "Tailwind CSS"],
        "experience_years": 1.5,
        "preferred_roles": ["Frontend Developer"],
        "preferred_locations": ["Remote"],
        "employment_type": "Full-time",
    }
    fe_job = {
        "title": "Junior Frontend Developer",
        "company": "UICo",
        "location": "Remote",
        "description": "Build UI with React, TypeScript, JavaScript, HTML, CSS, Tailwind CSS.",
        "requirements": ["React", "TypeScript", "HTML", "CSS"],
        "employment_type": "Full-time",
        "is_demo": False,
    }
    m2 = compute_deterministic_match(fe_profile, [], "", fe_job)
    assert m2["priority_tier"] == "High Priority"
    assert m2["match_score"] >= 85.0

    # 3. Full-Stack candidate vs Account Executive role (with Communication soft-skill overlap!)
    ae_job = {
        "title": "Account Executive, DACH, Commercial",
        "company": "Stripe",
        "location": "Remote",
        "description": "Enterprise sales role requiring strong communication skills and closing deals.",
        "requirements": ["Communication"],
        "employment_type": "Full-time",
        "is_demo": False,
    }
    m3 = compute_deterministic_match(fs_profile, ["Communication"], "", ae_job)
    assert m3["category_mismatch"] is True
    assert m3["priority_tier"] != "High Priority"
    assert m3["match_score"] < 45.0
    assert m3["score_breakdown"]["soft_skills"] <= 5.0
    assert m3["score_breakdown"]["category_penalty"] == -25.0

    # 4. Technical candidate vs unrelated sales role
    assert detect_role_category("Regional Sales Manager") == "sales"
    sales_job = {
        "title": "Regional Sales Manager",
        "company": "Corp",
        "location": "Remote",
        "description": "Lead revenue and sales quotas.",
        "requirements": [],
        "employment_type": "Full-time",
        "is_demo": False,
    }
    m4 = compute_deterministic_match(fe_profile, [], "", sales_job)
    assert m4["category_mismatch"] is True
    assert m4["priority_tier"] == "Low Match"

    # 5. Incomplete candidate profile / missing skills
    incomplete_profile = {"full_name": "hey", "skills": [], "experience_years": 0}
    m5 = compute_deterministic_match(incomplete_profile, [], "", fs_job)
    assert len(m5["missing_skills"]) >= 3
    assert any("technical skills" in w.lower() for w in m5["eligibility_warnings"])
    assert m5["priority_tier"] == "Low Match"


def test_profile_and_resume_validation_warnings(client):
    reg = client.post(
        "/auth/register",
        json={"name": "Short", "email": "warn41@example.com", "password": "StrongPass123!"},
    )
    headers = {"Authorization": f"Bearer {reg.json()['data']['access_token']}"}
    prof = client.post(
        "/profile",
        headers=headers,
        json={"full_name": "hey", "skills": [], "experience_years": 0},
    )
    assert prof.status_code == 201
    warnings = prof.json()["data"]["profile_warnings"]
    assert any("first and last name" in w.lower() for w in warnings)
    assert any("phone" in w.lower() for w in warnings)
    assert any("technical skills" in w.lower() for w in warnings)
