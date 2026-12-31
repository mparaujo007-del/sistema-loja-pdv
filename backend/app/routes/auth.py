"""Customer registration, JSON login and database-backed authorization."""

import secrets
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import (
    create_access_token,
    hash_password,
    read_access_token,
    verify_password,
)
from app.database import get_db
from app.models import User
from app.schemas.users import Token, UserLogin, UserRegistration, UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)
Database = Annotated[Session, Depends(get_db)]
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]

# Perform an Argon2 verification even when the email is unknown.
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))


def unauthorized(detail: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(credentials: Credentials, db: Database) -> User:
    error = unauthorized("Token ausente, inválido ou expirado.")
    if credentials is None:
        raise error
    try:
        user_id = read_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise error from None

    user = db.get(User, user_id)
    if user is None:
        raise error
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def is_admin(user: CurrentUser) -> User:
    if not user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso exclusivo para administradores.",
        )
    return user


@router.post("/register", response_model=UserResponse, status_code=201)
def register(payload: UserRegistration, db: Database) -> UserResponse:
    user = User(
        full_name=payload.full_name,
        email=payload.email,
        password_hash=hash_password(payload.password.get_secret_value()),
        is_admin=False,
    )
    try:
        with db.begin():
            db.add(user)
            db.flush()
            result = UserResponse.model_validate(user)
    except IntegrityError as exc:
        # The unique index also covers concurrent registrations.
        if "UNIQUE constraint failed: users.email" not in str(exc.orig):
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="E-mail já cadastrado.",
        ) from None
    return result


@router.post("/login", response_model=Token)
def login(payload: UserLogin, db: Database, response: Response) -> Token:
    # Release SQLite's read transaction before the expensive password check.
    with db.begin():
        account = db.execute(
            select(User.id, User.password_hash).where(User.email == payload.email)
        ).one_or_none()
    stored_hash = account.password_hash if account else DUMMY_HASH
    valid = verify_password(payload.password.get_secret_value(), stored_hash)
    if not valid or account is None:
        raise unauthorized("E-mail ou senha inválidos.")

    response.headers["Cache-Control"] = "no-store"
    return Token(access_token=create_access_token(account.id))


@router.get("/me", response_model=UserResponse)
def read_profile(user: CurrentUser, response: Response) -> UserResponse:
    response.headers["Cache-Control"] = "no-store"
    return UserResponse.model_validate(user)
