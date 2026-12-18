"""Shared FastAPI dependencies for authentication and standardized responses."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database
from pymongo.errors import PyMongoError

from app.database import get_database
from app.utils.security import decode_access_token, parse_object_id

bearer_scheme = HTTPBearer(auto_error=False)


def success_response(message: str, data: Any = None) -> dict[str, Any]:
    """Build standard ApplyFlow success envelope."""
    return {
        "success": True,
        "message": message,
        "data": data,
    }


def error_response(message: str, detail: str = "") -> dict[str, Any]:
    """Build standard ApplyFlow error envelope."""
    return {
        "success": False,
        "message": message,
        "detail": detail or message,
    }


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Database = Depends(get_database),
) -> dict[str, Any]:
    """Validate JWT Bearer token and return the authenticated user document."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    user_id_str = payload.get("sub")
    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_oid = parse_object_id(user_id_str, field_name="user_id")
    try:
        user = db.users.find_one({"_id": user_oid})
    except PyMongoError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is currently unavailable.",
        ) from exc

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return {
        "id": str(user["_id"]),
        "name": user["name"],
        "email": user["email"],
        "created_at": user["created_at"],
    }
