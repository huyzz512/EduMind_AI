"""Shared FastAPI dependencies enforcing JWT and role permissions."""
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token, decode_session_token
from app.db.models import User
from app.db.session import get_db

# Swagger's Authorize button will POST username=email + password to this URL.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_current_user(
    request: Request,
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    # Swagger/API scripts keep Bearer JWT; the web app uses an HttpOnly session.
    cookie_token = request.cookies.get("edumind_session") if not token else None
    if not token and not cookie_token:
        raise HTTPException(status_code=401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    if cookie_token and request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        # Reject cross-origin form POST / CSRF. Browser fetch always supplies Origin.
        # Do not trust an arbitrary client-supplied forwarded Host header.
        origin = request.headers.get("origin", "")
        if origin not in settings.cors_origins:
            raise HTTPException(status_code=403, detail="Invalid request origin")
    try:
        user_id = decode_access_token(token, settings) if token else decode_session_token(cookie_token, settings)
    except RuntimeError:
        raise HTTPException(status_code=503, detail="JWT signing is not configured") from None
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    # Always look up the current user in DB: disabled users lose access immediately.
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Administrator role required")
    return user
