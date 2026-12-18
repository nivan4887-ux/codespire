"""Authentication service for registration and login."""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException, status
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.models.user import UserLoginRequest, UserRegisterRequest
from app.utils.security import create_access_token, hash_password, utc_now, verify_password


def _serialize_user(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(doc["_id"]),
        "name": doc["name"],
        "email": doc["email"],
        "created_at": doc["created_at"],
    }


def register_user(db: Database, payload: UserRegisterRequest) -> dict[str, Any]:
    """Register a new user with hashed password and return access token + user data."""
    existing = db.users.find_one({"email": payload.email})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user_doc = {
        "name": payload.name,
        "email": payload.email,
        "hashed_password": hash_password(payload.password),
        "created_at": utc_now(),
    }

    try:
        result = db.users.insert_one(user_doc)
    except DuplicateKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    user_doc["_id"] = result.inserted_id
    user_data = _serialize_user(user_doc)
    token, expire_minutes = create_access_token(
        subject=user_data["id"],
        extra_claims={"email": user_data["email"]},
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": expire_minutes,
        "user": user_data,
    }


def login_user(db: Database, payload: UserLoginRequest) -> dict[str, Any]:
    """Authenticate a user by email and password and return a JWT token."""
    user = db.users.find_one({"email": payload.email})
    if not user or not verify_password(payload.password, user.get("hashed_password", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_data = _serialize_user(user)
    token, expire_minutes = create_access_token(
        subject=user_data["id"],
        extra_claims={"email": user_data["email"]},
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in_minutes": expire_minutes,
        "user": user_data,
    }
