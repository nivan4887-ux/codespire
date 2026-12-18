"""Authentication endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pymongo.database import Database

from app.database import get_database
from app.dependencies import get_current_user, success_response
from app.models.user import UserLoginRequest, UserRegisterRequest
from app.services.auth_service import login_user, register_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", status_code=status.HTTP_201_CREATED, summary="Register a new user")
def register(payload: UserRegisterRequest, db: Database = Depends(get_database)) -> dict:
    data = register_user(db, payload)
    return success_response(message="User registered successfully", data=data)


@router.post("/login", status_code=status.HTTP_200_OK, summary="Login and obtain JWT token")
def login(payload: UserLoginRequest, db: Database = Depends(get_database)) -> dict:
    data = login_user(db, payload)
    return success_response(message="Login successful", data=data)


@router.get("/me", status_code=status.HTTP_200_OK, summary="Get authenticated user info")
def get_me(current_user: dict = Depends(get_current_user)) -> dict:
    return success_response(message="Authenticated user retrieved successfully", data=current_user)
