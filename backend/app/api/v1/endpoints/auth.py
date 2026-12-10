"""Register and login APIs. Password never appears in API responses."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, create_session_token, hash_password, verify_password
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import ChangePasswordRequest, RegisterRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=201)
def register(
    data: RegisterRequest,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    # Normalize to avoid duplicate email with uppercase/lowercase variations.
    email = str(data.email).strip().lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        email=email,
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role="user",  # Never accept admin role from public registration.
    )
    db.add(user)
    try:
        db.commit()  # Unique DB index also prevents concurrent duplicate registration.
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Email already registered") from None
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TokenResponse:
    # In Swagger, 'username' input is the registered email address.
    email = form.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email))

    # The same generic error is used for unknown email and wrong password.
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        token = create_access_token(user.id, settings, user.token_version)
    except RuntimeError:
        raise HTTPException(status_code=503, detail="JWT signing is not configured") from None

    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_access_token_minutes * 60,
    )


@router.get("/me", response_model=UserResponse)
def get_my_profile(user: Annotated[User, Depends(get_current_user)]) -> User:
    return user


@router.post("/session-login", response_model=UserResponse)
def browser_session_login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    """Create a persistent HttpOnly cookie for Next.js without exposing a JWT to JS.

    Swagger's existing /auth/login Bearer endpoint stays backward compatible.
    """
    email = form.username.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active or not verify_password(form.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    try:
        signed = create_session_token(user.id, settings, user.token_version)
    except RuntimeError:
        raise HTTPException(status_code=503, detail="JWT signing is not configured") from None
    response.set_cookie(
        key="edumind_session", value=signed, httponly=True,
        max_age=settings.browser_session_hours * 3600,
        secure=settings.environment == "production", samesite="lax", path="/api/v1",
    )
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post("/session-logout", status_code=204)
def browser_session_logout(response: Response) -> None:
    # Clearing browser cookie works even when the session token already expired.
    response.delete_cookie(key="edumind_session", path="/api/v1", samesite="lax", httponly=True)
    return None


@router.post("/logout-all", status_code=204)
def logout_all(response: Response, user: Annotated[User, Depends(get_current_user)],
               db: Annotated[Session, Depends(get_db)]) -> None:
    db.execute(update(User).where(User.id == user.id).values(token_version=User.token_version + 1))
    db.commit()
    response.delete_cookie("edumind_session", path="/api/v1", httponly=True, samesite="lax")


@router.post("/change-password", status_code=204)
def change_password(data: ChangePasswordRequest, response: Response,
                    user: Annotated[User, Depends(get_current_user)],
                    db: Annotated[Session, Depends(get_db)]) -> None:
    # Lock and reload: concurrent password changes cannot verify against a stale hash.
    locked = db.scalar(select(User).where(User.id == user.id).with_for_update()
                       .execution_options(populate_existing=True))
    if not verify_password(data.current_password, locked.password_hash):
        raise HTTPException(status_code=401, detail="Invalid current password")
    locked.password_hash = hash_password(data.new_password)
    locked.token_version += 1
    db.commit()
    response.delete_cookie("edumind_session", path="/api/v1", httponly=True, samesite="lax")
