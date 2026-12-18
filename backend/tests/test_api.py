"""End-to-end automated tests for ApplyFlow Phase 1 backend."""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

from docx import Document


def _make_docx_bytes(text: str) -> bytes:
    """Create a valid in-memory DOCX document."""
    doc = Document()
    for line in text.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pdf_bytes(text: str) -> bytes:
    """Create a valid in-memory PDF document using PyMuPDF."""
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _register_and_get_headers(
    client,
    name: str = "Alex Morgan",
    email: str = "alex@example.com",
    password: str = "StrongPass123!",
) -> tuple[dict[str, str], dict]:
    resp = client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["success"] is True
    token = body["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}, body["data"]["user"]


def test_root_and_health_endpoints(client):
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.json()["success"] is True
    assert "ApplyFlow" in root_resp.json()["data"]["name"]

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    body = health_resp.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ok"
    assert body["data"]["database"]["connected"] is True
    assert body["data"]["ai_matching"]["mode"] == "deterministic_fallback"


def test_auth_register_login_and_me(client):
    headers, user = _register_and_get_headers(client)
    assert user["email"] == "alex@example.com"
    assert "password" not in user
    assert "hashed_password" not in user

    # Duplicate email returns 409 with standard error envelope.
    dup_resp = client.post(
        "/auth/register",
        json={"name": "Alex Duplicate", "email": "alex@example.com", "password": "StrongPass123!"},
    )
    assert dup_resp.status_code == 409
    assert dup_resp.json()["success"] is False

    # Wrong password returns 401.
    bad_login = client.post(
        "/auth/login",
        json={"email": "alex@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["success"] is False

    # Correct login succeeds.
    login_resp = client.post(
        "/auth/login",
        json={"email": "alex@example.com", "password": "StrongPass123!"},
    )
    assert login_resp.status_code == 200
    assert login_resp.json()["success"] is True
    assert "access_token" in login_resp.json()["data"]

    # Protected /auth/me requires token.
    assert client.get("/auth/me").status_code == 401
    me_resp = client.get("/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["data"]["email"] == "alex@example.com"


def test_profile_create_get_update(client):
    headers, _ = _register_and_get_headers(client)

    # Not created yet -> 404
    assert client.get("/profile", headers=headers).status_code == 404

    payload = {
        "full_name": "Alex Morgan",
        "education": "Undergraduate",
        "degree": "B.S. Computer Science",
        "university": "State University",
        "graduation_year": 2023,
        "skills": ["Python", "FastAPI", "MongoDB", "Docker"],
        "experience_years": 2.5,
        "experience_description": "Developed production REST APIs with FastAPI and MongoDB.",
        "preferred_roles": ["Backend Engineer", "Python Developer"],
        "preferred_locations": ["Remote"],
        "preferred_salary": "$100,000",
        "employment_type": "Full-time",
    }
    create_resp = client.post("/profile", json=payload, headers=headers)
    assert create_resp.status_code == 201
    assert create_resp.json()["data"]["skills"] == ["Python", "FastAPI", "MongoDB", "Docker"]

    # Duplicate POST -> 409
    assert client.post("/profile", json=payload, headers=headers).status_code == 409

    # GET returns created profile
    get_resp = client.get("/profile", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["data"]["experience_years"] == 2.5

    # PUT updates subset of fields
    update_resp = client.put(
        "/profile",
        json={"skills": ["Python", "FastAPI", "MongoDB", "Docker", "Git"], "experience_years": 3.0},
        headers=headers,
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["data"]["experience_years"] == 3.0
    assert "Git" in update_resp.json()["data"]["skills"]


def test_resume_validation_and_parsing(client):
    headers_a, _ = _register_and_get_headers(client, email="usera@example.com")
    headers_b, _ = _register_and_get_headers(client, email="userb@example.com")

    # Reject unsupported extension
    bad_ext = client.post(
        "/resume/upload",
        files={"file": ("resume.txt", b"Python developer resume text", "text/plain")},
        headers=headers_a,
    )
    assert bad_ext.status_code == 400
    assert bad_ext.json()["success"] is False

    # Reject renamed fake PDF
    fake_pdf = client.post(
        "/resume/upload",
        files={"file": ("resume.pdf", b"not actually a pdf", "application/pdf")},
        headers=headers_a,
    )
    assert fake_pdf.status_code == 400

    # Reject oversized file (> 5 MB)
    oversized = b"%PDF-1.4\n" + (b"0" * (5 * 1024 * 1024 + 10))
    big_resp = client.post(
        "/resume/upload",
        files={"file": ("big.pdf", oversized, "application/pdf")},
        headers=headers_a,
    )
    assert big_resp.status_code == 413

    # Valid DOCX upload extracts text and skills
    docx_bytes = _make_docx_bytes(
        "Alex Morgan\nBackend Engineer skilled in Python, FastAPI, MongoDB, Docker, Git, and pytest."
    )
    docx_resp = client.post(
        "/resume/upload",
        files={
            "file": (
                "alex_resume.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=headers_a,
    )
    assert docx_resp.status_code == 201, docx_resp.text
    resume_data = docx_resp.json()["data"]
    assert "Python" in resume_data["skills_extracted"]
    assert "FastAPI" in resume_data["skills_extracted"]
    assert "MongoDB" in resume_data["skills_extracted"]
    assert "stored_filename" not in resume_data

    # Valid PDF upload works
    pdf_bytes = _make_pdf_bytes("Experience with React, TypeScript, and PostgreSQL.")
    pdf_resp = client.post(
        "/resume/upload",
        files={"file": ("react_resume.pdf", pdf_bytes, "application/pdf")},
        headers=headers_a,
    )
    assert pdf_resp.status_code == 201, pdf_resp.text
    assert "React" in pdf_resp.json()["data"]["skills_extracted"]

    # Cross-user isolation: User B cannot see or delete User A's resumes
    list_b = client.get("/resume", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.json()["data"] == []

    del_cross = client.delete(f"/resume/{resume_data['id']}", headers=headers_b)
    assert del_cross.status_code == 404

    # User A can delete own resume
    del_ok = client.delete(f"/resume/{resume_data['id']}", headers=headers_a)
    assert del_ok.status_code == 200


def test_job_sync_filtering_and_greenhouse_mock(client):
    headers, _ = _register_and_get_headers(client)

    # Without configured boards, sync seeds clearly labeled demo jobs without duplicates.
    sync1 = client.post("/jobs/sync", headers=headers)
    assert sync1.status_code == 200
    assert sync1.json()["data"]["used_demo_fallback"] is True
    inserted_first = sync1.json()["data"]["inserted_count"]
    assert inserted_first >= 3

    # Running sync again should not create duplicates.
    sync2 = client.post("/jobs/sync", headers=headers)
    assert sync2.status_code == 200
    assert sync2.json()["data"]["inserted_count"] == 0
    assert sync2.json()["data"]["total_jobs"] == inserted_first

    # Filtering works.
    filtered = client.get("/jobs", params={"role": "Backend", "location": "Remote"})
    assert filtered.status_code == 200
    items = filtered.json()["data"]["items"]
    assert len(items) >= 1
    assert items[0]["is_demo"] is True

    # Mock Greenhouse public board response.
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "jobs": [
            {
                "id": 999001,
                "title": "Senior Python Engineer",
                "location": {"name": "Remote - Global"},
                "content": "<p>Build APIs with Python, FastAPI, Docker, and PostgreSQL. 3+ years experience.</p>",
                "absolute_url": "https://boards.greenhouse.io/acme/jobs/999001",
                "updated_at": "2026-12-01T10:00:00Z",
            }
        ]
    }
    mock_response.raise_for_status.return_value = None

    with patch("app.services.job_service.httpx.Client") as mock_client_cls:
        mock_instance = mock_client_cls.return_value.__enter__.return_value
        mock_instance.get.return_value = mock_response

        gh_sync = client.post(
            "/jobs/sync",
            json={"boards": ["acme-test"], "include_demo_fallback": False},
            headers=headers,
        )
        assert gh_sync.status_code == 200
        gh_data = gh_sync.json()["data"]
        assert gh_data["used_demo_fallback"] is False
        assert gh_data["boards_succeeded"] == ["greenhouse:acme-test"]
        assert gh_data["inserted_count"] == 1


def test_matching_approval_and_application_preparation_workflow(client):
    headers, _ = _register_and_get_headers(client)

    # Create profile and upload resume
    client.post(
        "/profile",
        json={
            "full_name": "Alex Morgan",
            "education": "Undergraduate",
            "degree": "B.S. Computer Science",
            "university": "State University",
            "graduation_year": 2023,
            "skills": ["Python", "FastAPI", "MongoDB", "Docker", "Git"],
            "experience_years": 2.5,
            "experience_description": "Built FastAPI services backed by MongoDB and deployed via Docker.",
            "preferred_roles": ["Backend Python Engineer"],
            "preferred_locations": ["Remote"],
            "employment_type": "Full-time",
        },
        headers=headers,
    )
    docx_bytes = _make_docx_bytes("Alex Morgan\nSkills: Python, FastAPI, MongoDB, Docker, pytest, REST APIs.")
    client.post(
        "/resume/upload",
        files={
            "file": (
                "resume.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=headers,
    )

    # Seed demo jobs
    client.post("/jobs/sync", headers=headers)

    # Match recommendations are deterministic and ranked
    match_resp_1 = client.get("/jobs/matched", headers=headers)
    match_resp_2 = client.get("/jobs/matched", headers=headers)
    assert match_resp_1.status_code == 200
    items_1 = match_resp_1.json()["data"]["items"]
    items_2 = match_resp_2.json()["data"]["items"]
    assert len(items_1) >= 3
    assert items_1[0]["match_score"] == items_2[0]["match_score"]
    assert items_1[0]["match_score"] >= items_1[-1]["match_score"]
    assert "Backend Python Engineer" in items_1[0]["job"]["title"]
    assert items_1[0]["match_score"] >= 70.0
    assert items_1[0]["matching_mode"] == "deterministic"
    assert "Python" in items_1[0]["matched_skills"]

    top_job_id = items_1[0]["job_id"]
    other_job_id = items_1[1]["job_id"]

    # Preparing an application before approval must fail
    pre_approve_app = client.post(f"/applications/prepare/{top_job_id}", headers=headers)
    assert pre_approve_app.status_code == 400

    # Rejecting a job blocks application preparation
    reject_resp = client.post(
        f"/approvals/{other_job_id}",
        json={"status": "rejected"},
        headers=headers,
    )
    assert reject_resp.status_code == 201
    assert client.post(f"/applications/prepare/{other_job_id}", headers=headers).status_code == 400

    # Approve top job (automatically prepares application for demo job without queueing submission)
    approve_resp = client.post(
        f"/approvals/{top_job_id}",
        json={"status": "approved"},
        headers=headers,
    )
    assert approve_resp.status_code == 201
    approve_data = approve_resp.json()["data"]
    assert approve_data["status"] == "approved"
    assert approve_data["application"] is not None
    assert approve_data["application"]["status"] == "Prepared"
    assert approve_data["workflow"]["queued"] is False

    # Duplicate approval blocked
    dup_approval = client.post(
        f"/approvals/{top_job_id}",
        json={"status": "approved"},
        headers=headers,
    )
    assert dup_approval.status_code == 409

    # List approvals
    approvals_list = client.get("/approvals", headers=headers)
    assert approvals_list.status_code == 200
    assert approvals_list.json()["data"]["total"] == 2

    # Calling manual prepare again is safely rejected as duplicate (409)
    assert client.post(f"/applications/prepare/{top_job_id}", headers=headers).status_code == 409
    app_data = approve_data["application"]
    assert app_data["status"] == "Prepared"
    assert app_data["generation_mode"] == "template"
    assert "Alex Morgan" in app_data["tailored_resume"]
    assert "Alex Morgan" in app_data["cover_letter"]
    assert "State University" in app_data["tailored_resume"]

    # List & get single application
    apps_list = client.get("/applications", headers=headers)
    assert apps_list.status_code == 200
    assert apps_list.json()["data"]["total"] == 1

    app_id = app_data["id"]
    single_app = client.get(f"/applications/{app_id}", headers=headers)
    assert single_app.status_code == 200
    assert single_app.json()["data"]["id"] == app_id

    # Update application status
    status_resp = client.patch(
        f"/applications/{app_id}/status",
        json={"status": "Ready for Review"},
        headers=headers,
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["data"]["status"] == "Ready for Review"

    # Invalid status rejected with 422
    bad_status = client.patch(
        f"/applications/{app_id}/status",
        json={"status": "AutoSubmitted"},
        headers=headers,
    )
    assert bad_status.status_code == 422


def test_openapi_docs_available(client):
    schema_resp = client.get("/openapi.json")
    assert schema_resp.status_code == 200
    paths = schema_resp.json()["paths"]
    for expected in [
        "/",
        "/health",
        "/auth/register",
        "/auth/login",
        "/auth/me",
        "/profile",
        "/resume/upload",
        "/resume",
        "/resume/{resume_id}",
        "/jobs",
        "/jobs/matched",
        "/jobs/sync",
        "/jobs/{job_id}",
        "/approvals/{job_id}",
        "/approvals",
        "/applications/prepare/{job_id}",
        "/applications",
        "/applications/{application_id}",
        "/applications/{application_id}/status",
    ]:
        assert expected in paths, f"Missing route in OpenAPI schema: {expected}"

    docs_resp = client.get("/docs")
    assert docs_resp.status_code == 200
