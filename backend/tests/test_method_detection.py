"""Automated tests for intelligent application method detection and safe email guards."""

from __future__ import annotations

from unittest.mock import patch

from bson import ObjectId

from app.utils.method_detector import detect_application_method


def _register_headers(client, email: str) -> dict[str, str]:
    resp = client.post(
        "/auth/register",
        json={"name": "Method Test User", "email": email, "password": "StrongPass123!"},
    )
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def test_all_six_application_method_classifications():
    # 1. DIRECT_FORM (Greenhouse / Lever)
    direct = detect_application_method(
        description="Build scalable APIs with Python and FastAPI.",
        job_url="https://boards.greenhouse.io/acme/jobs/12345",
    )
    assert direct["application_method"] == "DIRECT_FORM"
    assert direct["requires_form"] is True
    assert direct["requires_email"] is False
    assert direct["verified_recipient_email"] is None

    # 2. GOOGLE_FORM
    gform = detect_application_method(
        description="Please apply using our Google Form: https://docs.google.com/forms/d/e/1FAIpQLScTest/viewform",
        job_url="https://careers.example.org/role",
    )
    assert gform["application_method"] == "GOOGLE_FORM"
    assert gform["form_url"].startswith("https://docs.google.com/forms/")
    assert gform["requires_form"] is True
    assert gform["requires_email"] is False

    # 3. EMAIL (explicit intent + real non-placeholder address)
    email_only = detect_application_method(
        description="To apply, please send your resume to careers@realstartup.io with your portfolio.",
        job_url="",
    )
    assert email_only["application_method"] == "EMAIL"
    assert email_only["verified_recipient_email"] == "careers@realstartup.io"
    assert email_only["requires_email"] is True
    assert email_only["requires_form"] is False

    # 4. FORM_THEN_EMAIL (both form and email required in sequence)
    hybrid = detect_application_method(
        description=(
            "Complete the form at https://forms.gle/AbCdEf123 and then email your resume to "
            "talent@realstartup.io referencing your submission."
        ),
        job_url="",
    )
    assert hybrid["application_method"] == "FORM_THEN_EMAIL"
    assert hybrid["requires_form"] is True
    assert hybrid["requires_email"] is True
    assert hybrid["verified_recipient_email"] == "talent@realstartup.io"

    # 5. MANUAL (custom portal URL or placeholder email rejected)
    manual = detect_application_method(
        description="Send your resume to hiring@company.com or visit our careers page.",
        job_url="https://stripe.com/jobs/search?gh_jid=8470912",
    )
    assert manual["application_method"] == "MANUAL"
    assert manual["verified_recipient_email"] is None

    # 6. UNKNOWN (no URL, no instructions, no verified email)
    unknown = detect_application_method(
        description="We are looking for a strong software engineer who loves distributed systems.",
        job_url="",
    )
    assert unknown["application_method"] == "UNKNOWN"
    assert unknown["requires_form"] is False
    assert unknown["requires_email"] is False


def test_email_guards_hybrid_order_and_duplicate_prevention(client, test_db):
    headers = _register_headers(client, "emailguards@example.com")
    client.post(
        "/profile",
        headers=headers,
        json={"full_name": "Test Candidate", "skills": ["Python", "FastAPI"]},
    )

    # A. Non-email DIRECT_FORM job should NOT generate an email draft
    direct_job_id = str(
        test_db.jobs.insert_one(
            {
                "external_job_id": "direct-1",
                "title": "Backend Engineer",
                "company": "RealCo",
                "location": "Remote",
                "description": "Python FastAPI API development.",
                "requirements": ["Python"],
                "employment_type": "Full-time",
                "source": "greenhouse",
                "application_method": "DIRECT_FORM",
                "requires_form": True,
                "requires_email": False,
                "job_url": "https://boards.greenhouse.io/realco/jobs/1",
                "is_demo": False,
                "is_active": True,
            }
        ).inserted_id
    )
    r_direct = client.post(f"/approvals/{direct_job_id}", headers=headers, json={"status": "approved"})
    direct_app_id = r_direct.json()["data"]["application"]["id"]
    draft_none = client.get(f"/applications/{direct_app_id}/email-draft", headers=headers)
    assert draft_none.status_code == 200
    assert draft_none.json()["data"]["required"] is False

    # B. FORM_THEN_EMAIL job blocks email send BEFORE form is completed
    hybrid_job_id = str(
        test_db.jobs.insert_one(
            {
                "external_job_id": "hybrid-1",
                "title": "Product Engineer",
                "company": "HybridCo",
                "location": "Remote",
                "description": "Complete the form and then email your resume to talent@hybridco.io",
                "requirements": ["Python"],
                "employment_type": "Full-time",
                "source": "greenhouse",
                "application_method": "FORM_THEN_EMAIL",
                "verified_recipient_email": "talent@hybridco.io",
                "form_url": "https://forms.gle/HybridForm1",
                "requires_form": True,
                "requires_email": True,
                "job_url": "https://forms.gle/HybridForm1",
                "is_demo": False,
                "is_active": True,
            }
        ).inserted_id
    )
    r_hybrid = client.post(f"/approvals/{hybrid_job_id}", headers=headers, json={"status": "approved"})
    hybrid_app_id = r_hybrid.json()["data"]["application"]["id"]

    # Missing authorization -> 400
    assert (
        client.post(
            f"/applications/{hybrid_app_id}/email-send",
            headers=headers,
            json={"authorized": False},
        ).status_code
        == 400
    )

    # Form not completed yet -> 400 even with authorized=True
    r_blocked = client.post(
        f"/applications/{hybrid_app_id}/email-send",
        headers=headers,
        json={"authorized": True},
    )
    assert r_blocked.status_code == 400
    assert "form" in r_blocked.json()["detail"].lower()

    # Mark form completed (simulating verified form submission)
    test_db.applications.update_one(
        {"_id": ObjectId(hybrid_app_id)},
        {"$set": {"form_status": "completed"}},
    )

    # Mock Gmail send success
    with patch("app.routes.applications.send_authorized_gmail") as mock_send:
        mock_send.return_value = {
            "message_id": "gmail-msg-12345",
            "thread_id": "gmail-thread-99",
            "sender": "candidate@gmail.com",
            "recipient": "talent@hybridco.io",
        }
        r_sent = client.post(
            f"/applications/{hybrid_app_id}/email-send",
            headers=headers,
            json={"authorized": True},
        )
        assert r_sent.status_code == 200
        assert r_sent.json()["data"]["message_id"] == "gmail-msg-12345"

        # Duplicate send -> 409 Conflict
        r_dup = client.post(
            f"/applications/{hybrid_app_id}/email-send",
            headers=headers,
            json={"authorized": True},
        )
        assert r_dup.status_code == 409

    # C. EMAIL-only job: placeholder recipient blocked, mocked failure leaves email_status="failed"
    email_job_id = str(
        test_db.jobs.insert_one(
            {
                "external_job_id": "email-1",
                "title": "Python Dev",
                "company": "MailCo",
                "location": "Remote",
                "description": "Send your resume to jobs@mailco.io",
                "requirements": ["Python"],
                "employment_type": "Full-time",
                "source": "lever",
                "application_method": "EMAIL",
                "verified_recipient_email": "jobs@mailco.io",
                "requires_form": False,
                "requires_email": True,
                "job_url": "",
                "is_demo": False,
                "is_active": True,
            }
        ).inserted_id
    )
    r_email = client.post(f"/approvals/{email_job_id}", headers=headers, json={"status": "approved"})
    email_app_id = r_email.json()["data"]["application"]["id"]

    # Placeholder override blocked -> 400
    assert (
        client.post(
            f"/applications/{email_app_id}/email-send",
            headers=headers,
            json={"to": "hiring@company.com", "authorized": True},
        ).status_code
        == 400
    )

    # Simulated Gmail API failure -> 502 and email_status="failed" (NOT Submitted!)
    with patch("app.routes.applications.send_authorized_gmail", side_effect=Exception("Gmail 503")):
        r_fail = client.post(
            f"/applications/{email_app_id}/email-send",
            headers=headers,
            json={"authorized": True},
        )
        assert r_fail.status_code == 502
        app_after = client.get(f"/applications/{email_app_id}", headers=headers).json()["data"]
        assert app_after["email_status"] == "failed"
        assert app_after["status"] != "Submitted"
        assert app_after["submission_verified"] is False
