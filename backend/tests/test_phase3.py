"""Automated tests for ApplyFlow Phase 3 autonomous engine features."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.services.execution_service import (
    claim_next_execution_job,
    enqueue_execution,
    finalize_execution_result,
)
from app.services.gmail_service import decrypt_secret, encrypt_secret
from app.services.sources.lever import normalize_lever_job
from app.utils.scoring import compute_deterministic_match
from app.worker.browser_worker import (
    check_missing_core_fields,
    detect_sensitive_questions,
    execute_playwright_application,
    is_supported_ats_url,
)


def _register_headers(client, email: str = "phase3@example.com") -> tuple[dict[str, str], str]:
    resp = client.post(
        "/auth/register",
        json={"name": "Phase Three User", "email": email, "password": "StrongPass123!"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["id"]


def test_lever_adapter_normalization_and_change_detection(client, test_db):
    headers, _ = _register_headers(client)

    raw_lever = {
        "id": "lev-123",
        "text": "Senior Backend Python Engineer",
        "categories": {"location": "Remote", "commitment": "Full-time"},
        "descriptionPlain": "Build APIs with Python, FastAPI, Docker. Apply at jobs@realcompany.io",
        "lists": [{"text": "Requirements", "content": "<li>3+ years Python experience</li>"}],
        "hostedUrl": "https://jobs.lever.co/acme/lev-123",
        "createdAt": 1730000000000,
    }
    normalized = normalize_lever_job("acme", raw_lever)
    assert normalized["source"] == "lever"
    assert normalized["ats_type"] == "lever"
    assert normalized["application_channel"] == "email"
    assert normalized["application_email"] == "jobs@realcompany.io"
    assert normalized["is_demo"] is False

    # Create profile so high-match notification triggers on new live Lever job
    client.post(
        "/profile",
        headers=headers,
        json={
            "full_name": "Phase Three User",
            "skills": ["Python", "FastAPI", "Docker"],
            "experience_years": 4,
            "preferred_roles": ["Backend Python Engineer"],
            "preferred_locations": ["Remote"],
            "employment_type": "Full-time",
        },
    )

    mock_resp = MagicMock()
    mock_resp.json.return_value = [raw_lever]
    mock_resp.raise_for_status.return_value = None

    with patch("app.services.sources.lever.httpx.Client") as mock_cls:
        mock_cls.return_value.__enter__.return_value.get.return_value = mock_resp

        r1 = client.post(
            "/jobs/sync",
            headers=headers,
            json={"lever_boards": ["acme"], "include_demo_fallback": False},
        )
        assert r1.status_code == 200
        d1 = r1.json()["data"]
        assert d1["inserted_count"] == 1
        assert d1["notifications_created"] == 1

        # Repeating sync must NOT duplicate jobs or notifications
        r2 = client.post(
            "/jobs/sync",
            headers=headers,
            json={"lever_boards": ["acme"], "include_demo_fallback": False},
        )
        assert r2.status_code == 200
        d2 = r2.json()["data"]
        assert d2["inserted_count"] == 0
        assert d2["unchanged_count"] == 1
        assert d2["notifications_created"] == 0

    sync_status = client.get("/jobs/sync/status")
    assert sync_status.status_code == 200
    assert sync_status.json()["data"]["last_sync"]["trigger"] == "manual"

    # Notifications API + dedup check
    notifs = client.get("/notifications", headers=headers)
    assert notifs.status_code == 200
    assert notifs.json()["data"]["unread_count"] == 1
    nid = notifs.json()["data"]["items"][0]["id"]
    assert client.patch(f"/notifications/{nid}/read", headers=headers).status_code == 200
    assert client.get("/notifications?unread_only=true", headers=headers).json()["data"]["unread_count"] == 0


def test_job_sources_crud(client):
    headers, _ = _register_headers(client, email="sources@example.com")

    r_create = client.post(
        "/sources",
        headers=headers,
        json={"source_type": "lever", "identifier": "acme-labs"},
    )
    assert r_create.status_code == 201
    sid = r_create.json()["data"]["id"]

    # Duplicate rejected
    assert (
        client.post(
            "/sources",
            headers=headers,
            json={"source_type": "lever", "identifier": "acme-labs"},
        ).status_code
        == 409
    )

    assert client.get("/sources", headers=headers).json()["data"]["total"] == 1
    r_patch = client.patch(f"/sources/{sid}", headers=headers, json={"enabled": False})
    assert r_patch.status_code == 200
    assert r_patch.json()["data"]["enabled"] is False


def test_hard_eligibility_gate_and_priority_tiers():
    profile = {
        "skills": ["Python", "FastAPI"],
        "experience_years": 1,
        "preferred_roles": ["Backend Engineer"],
        "preferred_locations": ["Remote"],
        "employment_type": "Full-time",
        "eligibility_answers": {"requires_sponsorship": True},
    }
    blocked_job = {
        "title": "Backend Engineer",
        "company": "Restricted Corp",
        "location": "Remote",
        "description": "Must have minimum 5 years of experience. Unable to sponsor visas.",
        "requirements": ["Python", "FastAPI"],
        "employment_type": "Full-time",
        "is_demo": False,
    }
    result = compute_deterministic_match(profile, [], "", blocked_job)
    assert result["hard_eligibility_passed"] is False
    assert len(result["disqualifiers"]) >= 1
    assert result["priority_tier"] == "Low Match"


def test_execution_queue_verification_safeguard_and_demo_block(client, test_db):
    headers, user_id = _register_headers(client, email="exec@example.com")
    client.post("/jobs/sync", headers=headers)
    demo_job = client.get("/jobs").json()["data"]["items"][0]
    assert demo_job["is_demo"] is True

    # Approve and prepare demo job (auto_prepare=False tested separately; default auto-prepares safely)
    approve_demo = client.post(f"/approvals/{demo_job['id']}", headers=headers, json={"status": "approved"})
    assert approve_demo.status_code == 201
    assert approve_demo.json()["data"]["workflow"]["queued"] is False
    app_data = approve_demo.json()["data"]["application"]
    assert app_data is not None

    # Executing a [DEMO] job must be rejected
    assert client.post(f"/applications/{app_data['id']}/execute", headers=headers).status_code == 400

    # Email draft preview returns sent: False
    draft = client.get(f"/applications/{app_data['id']}/email-draft", headers=headers)
    assert draft.status_code == 200
    assert draft.json()["data"]["sent"] is False

    # Sending [DEMO] job via Gmail must be rejected
    assert client.post(f"/applications/{app_data['id']}/email-send", headers=headers, json={"to": "a@b.com"}).status_code == 400

    # Insert a non-demo job directly in test_db to test durable queue + verification safeguard
    real_job_id = test_db.jobs.insert_one(
        {
            "external_job_id": "real-1",
            "title": "Python Engineer",
            "company": "Real Co",
            "location": "Remote",
            "description": "Python FastAPI",
            "requirements": ["Python"],
            "employment_type": "Full-time",
            "source": "greenhouse",
            "ats_type": "greenhouse",
            "application_channel": "ats_form",
            "job_url": "https://boards.greenhouse.io/realco/jobs/123",
            "is_demo": False,
            "is_active": True,
        }
    ).inserted_id
    real_job_str = str(real_job_id)
    assert client.post(
        f"/approvals/{real_job_str}",
        headers=headers,
        json={"status": "approved", "auto_prepare": False},
    ).status_code == 201
    real_app = client.post(f"/applications/prepare/{real_job_str}", headers=headers).json()["data"]

    queued = enqueue_execution(test_db, user_id, real_app["id"])
    assert queued["status"] == "pending"
    claimed = claim_next_execution_job(test_db, worker_id="test-worker")
    assert claimed is not None
    assert claimed["status"] == "claimed"

    # Submitting WITHOUT confirmation evidence MUST downgrade to needs_user_action
    downgraded = finalize_execution_result(test_db, claimed, "submitted", "Claimed submit")
    assert downgraded["outcome"] == "needs_user_action"
    fetched = client.get(f"/applications/{real_app['id']}", headers=headers).json()["data"]
    assert fetched["status"] == "Needs User Action"
    assert fetched["submission_verified"] is False

    # Re-enqueue and finalize WITH verifiable confirmation reference
    enqueue_execution(test_db, user_id, real_app["id"])
    claimed2 = claim_next_execution_job(test_db, worker_id="test-worker")
    ok = finalize_execution_result(
        test_db,
        claimed2,
        "submitted",
        "Confirmed received",
        confirmation_reference="REF-9988",
        confirmation_url="https://boards.greenhouse.io/realco/confirmation",
    )
    assert ok["outcome"] == "submitted"
    fetched2 = client.get(f"/applications/{real_app['id']}", headers=headers).json()["data"]
    assert fetched2["status"] == "Submitted"
    assert fetched2["submission_verified"] is True
    assert fetched2["confirmation_reference"] == "REF-9988"

    events = client.get(f"/applications/{real_app['id']}/events", headers=headers)
    assert events.status_code == 200
    assert events.json()["data"]["total"] >= 3


def test_playwright_safety_guards_and_fernet_encryption():
    assert is_supported_ats_url("https://boards.greenhouse.io/stripe/jobs/123") is True
    assert is_supported_ats_url("https://jobs.lever.co/acme/abc") is True
    assert is_supported_ats_url("https://evil.example.com/phish") is False

    sensitive = detect_sensitive_questions(
        ["First Name", "Are you legally authorized to work?", "Veteran Status"],
        user_answers={},
    )
    assert len(sensitive) == 2

    missing = check_missing_core_fields({"full_name": "Alex"}, "alex@example.com")
    assert any(m["key"] == "phone" for m in missing)

    demo_res = execute_playwright_application(
        {"name": "Alex", "email": "alex@example.com"},
        {"full_name": "Alex"},
        None,
        {"is_demo": True, "job_url": "https://boards.greenhouse.io/acme/1"},
        {},
    )
    assert demo_res["outcome"] == "failed"

    secret = "refresh-token-sample-value"
    enc = encrypt_secret(secret)
    assert enc != secret
    assert decrypt_secret(enc) == secret


def test_approval_auto_prepare_routing(client, test_db):
    headers, _ = _register_headers(client, email="autoprep@example.com")
    client.post(
        "/profile",
        headers=headers,
        json={
            "full_name": "Auto Prep User",
            "skills": ["Python", "FastAPI"],
            "experience_years": 2,
            "contact_details": {"phone": "+1-555-0199"},
        },
    )

    # 1. Unsupported domain (stripe.com) -> auto-prepares & marks Needs User Action
    stripe_job_id = str(
        test_db.jobs.insert_one(
            {
                "external_job_id": "stripe-custom-1",
                "title": "Backend Engineer",
                "company": "Stripe",
                "location": "Remote",
                "description": "Python FastAPI",
                "requirements": ["Python"],
                "employment_type": "Full-time",
                "source": "greenhouse",
                "application_channel": "ats_form",
                "job_url": "https://stripe.com/jobs/search?gh_jid=123",
                "is_demo": False,
                "is_active": True,
            }
        ).inserted_id
    )
    r_stripe = client.post(f"/approvals/{stripe_job_id}", headers=headers, json={"status": "approved"})
    assert r_stripe.status_code == 201
    assert r_stripe.json()["data"]["workflow"]["stage"] == "Needs User Action"
    assert r_stripe.json()["data"]["workflow"]["queued"] is False
    assert r_stripe.json()["data"]["application"]["status"] == "Needs User Action"

    # 2. Supported Greenhouse domain, without auto_apply auth -> Ready for Automation
    gh_ready_id = str(
        test_db.jobs.insert_one(
            {
                "external_job_id": "gh-ready-1",
                "title": "API Engineer",
                "company": "Acme",
                "location": "Remote",
                "description": "Python",
                "requirements": ["Python"],
                "employment_type": "Full-time",
                "source": "greenhouse",
                "application_channel": "ats_form",
                "job_url": "https://boards.greenhouse.io/acme/jobs/111",
                "is_demo": False,
                "is_active": True,
            }
        ).inserted_id
    )
    r_ready = client.post(f"/approvals/{gh_ready_id}", headers=headers, json={"status": "approved"})
    assert r_ready.status_code == 201
    assert r_ready.json()["data"]["workflow"]["stage"] == "Ready for Automation"
    assert r_ready.json()["data"]["workflow"]["queued"] is False

    # 3. Supported Greenhouse domain WITH authorize_auto_apply=True -> queued automatically
    gh_auto_id = str(
        test_db.jobs.insert_one(
            {
                "external_job_id": "gh-auto-1",
                "title": "Platform Engineer",
                "company": "Acme",
                "location": "Remote",
                "description": "Python",
                "requirements": ["Python"],
                "employment_type": "Full-time",
                "source": "greenhouse",
                "application_channel": "ats_form",
                "job_url": "https://boards.greenhouse.io/acme/jobs/222",
                "is_demo": False,
                "is_active": True,
            }
        ).inserted_id
    )
    r_auto = client.post(
        f"/approvals/{gh_auto_id}",
        headers=headers,
        json={"status": "approved", "authorize_auto_apply": True},
    )
    assert r_auto.status_code == 201
    assert r_auto.json()["data"]["workflow"]["queued"] is True
    assert r_auto.json()["data"]["workflow"]["task_id"] is not None
    # Duplicate approval blocked
    assert client.post(f"/approvals/{gh_auto_id}", headers=headers, json={"status": "approved"}).status_code == 409
