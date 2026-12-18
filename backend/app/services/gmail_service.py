"""Authorized Gmail OAuth 2.0 integration, Fernet token encryption, and email drafting/sending."""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import HTTPException, status
from pymongo.database import Database

from app.config import get_settings
from app.utils.security import utc_now

logger = logging.getLogger(__name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
GMAIL_SCOPES = ["openid", "email", "https://www.googleapis.com/auth/gmail.send"]


def _get_fernet():
    """Return Fernet cipher using TOKEN_ENCRYPTION_KEY (never hardcodes a static secret)."""
    from cryptography.fernet import Fernet

    settings = get_settings()
    if settings.token_encryption_key:
        return Fernet(settings.token_encryption_key.encode("utf-8"))
    # Deterministic runtime derivation from JWT_SECRET only when explicit key not set.
    digest = hashlib.sha256(settings.jwt_secret.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secret(plaintext: str) -> str:
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def build_gmail_auth_url(db: Database, user_id: str) -> dict[str, str]:
    settings = get_settings()
    if not settings.gmail_oauth_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Gmail OAuth is not configured on the server. "
                "Set GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET in backend/.env."
            ),
        )

    state = secrets.token_urlsafe(32)
    db.oauth_connections.update_one(
        {"user_id": user_id, "provider": "google_gmail"},
        {
            "$set": {
                "oauth_state": state,
                "state_created_at": utc_now(),
            },
            "$setOnInsert": {
                "user_id": user_id,
                "provider": "google_gmail",
                "connected": False,
                "scopes": GMAIL_SCOPES,
            },
        },
        upsert=True,
    )

    params = {
        "client_id": settings.google_oauth_client_id,
        "redirect_uri": settings.google_oauth_redirect_uri,
        "response_type": "code",
        "scope": " ".join(GMAIL_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return {"auth_url": f"{GOOGLE_AUTH_URL}?{urlencode(params)}", "state": state}


def complete_gmail_oauth(db: Database, code: str, state: str) -> dict[str, Any]:
    settings = get_settings()
    if not settings.gmail_oauth_enabled:
        raise HTTPException(status_code=400, detail="Gmail OAuth is not configured.")

    record = db.oauth_connections.find_one({"provider": "google_gmail", "oauth_state": state})
    if not record:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state parameter.")

    try:
        with httpx.Client(timeout=15.0) as client:
            token_resp = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": settings.google_oauth_client_id,
                    "client_secret": settings.google_oauth_client_secret,
                    "redirect_uri": settings.google_oauth_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_resp.raise_for_status()
            tokens = token_resp.json()

            access_token = tokens.get("access_token", "")
            refresh_token = tokens.get("refresh_token", "")
            userinfo_resp = client.get(
                GOOGLE_USERINFO_URL,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            userinfo_resp.raise_for_status()
            email_address = userinfo_resp.json().get("email", "")
    except httpx.HTTPError as exc:
        logger.warning("Gmail OAuth exchange failed: %s", exc)
        raise HTTPException(status_code=502, detail="Google OAuth token exchange failed.") from exc

    now = utc_now()
    updates: dict[str, Any] = {
        "connected": True,
        "email_address": email_address,
        "scopes": GMAIL_SCOPES,
        "encrypted_access_token": encrypt_secret(access_token),
        "oauth_state": None,
        "connected_at": now,
        "revoked_at": None,
    }
    if refresh_token:
        updates["encrypted_refresh_token"] = encrypt_secret(refresh_token)

    db.oauth_connections.update_one({"_id": record["_id"]}, {"$set": updates})
    return {"connected": True, "email_address": email_address, "scopes": GMAIL_SCOPES}


def get_gmail_status(db: Database, user_id: str) -> dict[str, Any]:
    settings = get_settings()
    record = db.oauth_connections.find_one({"user_id": user_id, "provider": "google_gmail"})
    if not record or not record.get("connected"):
        return {
            "oauth_configured": settings.gmail_oauth_enabled,
            "connected": False,
            "email_address": None,
            "scopes": [],
        }
    return {
        "oauth_configured": settings.gmail_oauth_enabled,
        "connected": True,
        "email_address": record.get("email_address"),
        "scopes": record.get("scopes", GMAIL_SCOPES),
        "connected_at": record.get("connected_at"),
    }


def disconnect_gmail(db: Database, user_id: str) -> dict[str, Any]:
    db.oauth_connections.update_one(
        {"user_id": user_id, "provider": "google_gmail"},
        {
            "$set": {
                "connected": False,
                "encrypted_access_token": None,
                "encrypted_refresh_token": None,
                "oauth_state": None,
                "revoked_at": utc_now(),
            }
        },
    )
    return {"connected": False}


def build_email_draft(
    user_name: str,
    profile: dict[str, Any] | None,
    job: dict[str, Any],
    application: dict[str, Any],
    resume_doc: dict[str, Any] | None,
) -> dict[str, Any]:
    """Build a transparent, editable email draft preview (never falsely marked as sent)."""
    p = profile or {}
    full_name = p.get("full_name") or user_name or "Candidate"
    title = str(job.get("title") or "Role").replace("[DEMO] ", "")
    company = str(job.get("company") or "Hiring Team")
    recipient = job.get("application_email") or ""
    subject = f"Application for {title} — {full_name}"
    body = str(application.get("cover_letter") or "").strip()
    if not body:
        body = (
            f"Dear Hiring Team at {company},\n\n"
            f"I am applying for the {title} position. Please find my resume attached for your review.\n\n"
            f"Best regards,\n{full_name}"
        )

    return {
        "to": recipient,
        "subject": subject,
        "body": body,
        "attachment_filename": (resume_doc or {}).get("filename"),
        "attachment_available": bool((resume_doc or {}).get("stored_filename")),
        "is_demo_job": bool(job.get("is_demo", False)),
        "sent": False,
    }


def _refresh_access_token(db: Database, record: dict[str, Any]) -> str:
    settings = get_settings()
    enc_refresh = record.get("encrypted_refresh_token")
    if not enc_refresh:
        raise RuntimeError("Missing refresh token; user must reconnect Gmail.")
    refresh_token = decrypt_secret(enc_refresh)

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            GOOGLE_TOKEN_URL,
            data={
                "client_id": settings.google_oauth_client_id,
                "client_secret": settings.google_oauth_client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        resp.raise_for_status()
        new_token = resp.json().get("access_token", "")
        if not new_token:
            raise RuntimeError("Google did not return a refreshed access token.")
        db.oauth_connections.update_one(
            {"_id": record["_id"]},
            {"$set": {"encrypted_access_token": encrypt_secret(new_token)}},
        )
        return new_token


def send_authorized_gmail(
    db: Database,
    user_id: str,
    to_email: str,
    subject: str,
    body_text: str,
    resume_doc: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Send an authorized application email through the user's connected Gmail OAuth account.
    Returns verifiable Gmail message_id and thread_id.
    """
    settings = get_settings()
    if not settings.gmail_oauth_enabled:
        raise RuntimeError("Gmail OAuth credentials are not configured on the server.")

    record = db.oauth_connections.find_one({"user_id": user_id, "provider": "google_gmail", "connected": True})
    if not record or not record.get("encrypted_access_token"):
        raise RuntimeError("Gmail account is not connected. Authorize Gmail in Settings first.")

    sender = record.get("email_address") or "me"
    msg = MIMEMultipart()
    msg["To"] = to_email
    msg["From"] = sender
    msg["Subject"] = subject
    msg.attach(MIMEText(body_text, "plain", "utf-8"))

    if resume_doc and resume_doc.get("stored_filename"):
        candidate_path = (settings.uploads_dir / Path(resume_doc["stored_filename"]).name).resolve()
        if settings.uploads_dir.resolve() in candidate_path.parents and candidate_path.exists():
            part = MIMEBase("application", "octet-stream")
            part.set_payload(candidate_path.read_bytes())
            encoders.encode_base64(part)
            safe_name = resume_doc.get("filename") or "resume.pdf"
            part.add_header("Content-Disposition", f'attachment; filename="{safe_name}"')
            msg.attach(part)

    raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
    access_token = decrypt_secret(record["encrypted_access_token"])

    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            GMAIL_SEND_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"raw": raw_b64},
        )
        if resp.status_code == 401 and record.get("encrypted_refresh_token"):
            access_token = _refresh_access_token(db, record)
            resp = client.post(
                GMAIL_SEND_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                json={"raw": raw_b64},
            )
        resp.raise_for_status()
        payload = resp.json()

    message_id = payload.get("id")
    if not message_id:
        raise RuntimeError("Gmail API did not return a confirmation message ID.")
    return {
        "message_id": message_id,
        "thread_id": payload.get("threadId"),
        "sender": sender,
        "recipient": to_email,
    }
