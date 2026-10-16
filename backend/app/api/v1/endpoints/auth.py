"""Register and login APIs. Password never appears in API responses."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.config import Settings, get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import RegisterRequest, TokenResponse, UserResponse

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
        token = create_access_token(user.id, settings)
    except RuntimeError:
        raise HTTPException(status_code=503, detail="JWT signing is not configured") from None

    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_access_token_minutes * 60,
    )


@router.get("/me", response_model=UserResponse)
def get_my_profile(user: Annotated[User, Depends(get_current_user)]) -> User:
    return user
