"""Authentification de l'administrateur unique."""

import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from pwdlib import PasswordHash


router = APIRouter(prefix="/auth", tags=["Authentification"])
bearer_scheme = HTTPBearer(auto_error=False)
password_hasher = PasswordHash.recommended()
TOKEN_LIFETIME_MINUTES = 45


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


def _admin_configuration():
    username = os.getenv("ADMIN_USERNAME")
    password_hash = os.getenv("ADMIN_PASSWORD_HASH")
    secret = os.getenv("ADMIN_TOKEN_SECRET")

    if not username or not password_hash or not secret or len(secret) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="L'authentification administrateur n'est pas configurée.",
        )

    return username, password_hash, secret


@router.post("/login")
def login(payload: LoginRequest):
    """Authentifie l'administrateur et délivre un jeton temporaire."""

    username, password_hash, secret = _admin_configuration()

    username_valid = hmac.compare_digest(payload.username, username)

    try:
        password_valid = password_hasher.verify(
            payload.password, password_hash
        )
    except Exception:
        password_valid = False

    if not (username_valid and password_valid):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants administrateur invalides.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": username,
            "iat": now,
            "exp": now + timedelta(minutes=TOKEN_LIFETIME_MINUTES),
        },
        secret,
        algorithm="HS256",
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": TOKEN_LIFETIME_MINUTES * 60,
        "username": username,
    }


def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """Vérifie le jeton avant toute opération réservée à l'administrateur."""

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentification administrateur requise.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    username, _, secret = _admin_configuration()

    try:
        payload = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=["HS256"],
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton administrateur invalide ou expiré.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    token_username = payload.get("sub")
    if not isinstance(token_username, str) or not hmac.compare_digest(
        token_username, username
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Jeton administrateur invalide.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return username
