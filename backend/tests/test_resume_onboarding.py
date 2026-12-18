"""Automated tests for resume-first smart onboarding extraction and non-destructive persistence."""

from __future__ import annotations

import io

from docx import Document

from app.utils.resume_profile_extractor import extract_profile_from_resume


def _make_docx(text: str) -> bytes:
    doc = Document()
    for line in text.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_evidence_based_extraction_and_missing_fields():
    resume_text = """
Priya Sharma
priya.alt@gmail.com | +91 98765 43210 | Bengaluru, India

Education
B.Tech in Computer Science
National Institute of Technology
2024

Skills
Python, FastAPI, React, TypeScript, MongoDB, Docker, Communication skills

Experience
2 years of experience building web applications.
Software Engineer Intern at WebLabs

Projects
ApplyFlow — Built full-stack matching engine with React and FastAPI.
"""
    preview = extract_profile_from_resume(resume_text, account_email="priya@applyflow.io")
    ext = preview["extracted"]
    assert ext["full_name"] == "Priya Sharma"
    assert ext["phone"] is not None
    assert ext["email"] == "priya.alt@gmail.com"
    assert ext["email_mismatch"] is True
    assert ext["account_email"] == "priya@applyflow.io"
    assert ext["location"] == "Bengaluru, India"
    assert ext["education"] == "Undergraduate"
    assert ext["graduation_year"] == 2024
    assert "React" in ext["technical_skills"]
    assert "Python" in ext["technical_skills"]
    assert "Communication" in ext["soft_skills"]
    assert ext["experience_years"] == 2.0
    assert len(ext["projects"]) >= 1
    assert "Full-Stack Developer" in preview["suggestions"]["preferred_roles"]
    assert "email" in preview["needs_review"]

    # Sparse resume: missing fields MUST remain None / empty (never fabricated!)
    sparse = extract_profile_from_resume("Hello world minimal document", account_email="a@b.com")
    assert sparse["extracted"]["graduation_year"] is None
    assert sparse["extracted"]["experience_years"] is None
    assert sparse["extracted"]["university"] is None
    assert sparse["extracted"]["phone"] is None
    assert "experience_years" in sparse["needs_review"]
    assert "education" in sparse["needs_review"]


def test_upload_does_not_overwrite_profile_and_existing_user_defaults(client, test_db):
    reg = client.post(
        "/auth/register",
        json={"name": "Alex Morgan", "email": "alex.onboard@example.com", "password": "StrongPass123!"},
    )
    assert reg.status_code == 201
    token = reg.json()["data"]["access_token"]
    user_id = reg.json()["data"]["user"]["id"]
    headers = {"Authorization": f"Bearer {token}"}

    # No resume yet -> /resume/extract-profile returns 404
    assert client.post("/resume/extract-profile", headers=headers).status_code == 404

    # Existing legacy profile WITHOUT onboarding_completed defaults to True
    test_db.profiles.insert_one(
        {
            "user_id": user_id,
            "full_name": "Alex Manually Edited",
            "skills": ["Rust", "Go"],
            "experience_years": 5.0,
            "preferred_roles": ["Systems Engineer"],
            "updated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        }
    )
    prof_before = client.get("/profile", headers=headers).json()["data"]
    assert prof_before["onboarding_completed"] is True

    # Uploading a new resume (twice / duplicate upload) MUST NOT overwrite manual profile
    docx_bytes = _make_docx("Other Name\nSkills\nPython, React, HTML, CSS\n1 year of experience")
    for _ in range(2):
        up = client.post(
            "/resume/upload",
            headers=headers,
            files={
                "file": (
                    "resume.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert up.status_code == 201
        assert "extracted_profile" in up.json()["data"]

    prof_after = client.get("/profile", headers=headers).json()["data"]
    assert prof_after["full_name"] == "Alex Manually Edited"
    assert prof_after["skills"] == ["Rust", "Go"]
    assert prof_after["experience_years"] == 5.0

    # /resume/extract-profile succeeds using latest upload
    ext_resp = client.post("/resume/extract-profile", headers=headers)
    assert ext_resp.status_code == 200
    assert "React" in ext_resp.json()["data"]["extracted"]["technical_skills"]
