"""Hash password with Argon2id; sign JWT with HS256.

NO database passwords or hard-coded JWT keys are stored here.
"""
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError, VerificationError

from app.core.config import Settings

# One reusable hasher; Argon2id stores its algorithm parameters/salt in each hash.
password_hasher = PasswordHasher()
JWT_ISSUER = "edumind-backend"
JWT_AUDIENCE = "edumind-web"
JWT_ALGORITHM = "HS256"  # Pinned; never trust the token's declared algorithm.


def hash_password(plain_password: str) -> str:
    """Only the hash is stored in users.password_hash."""
    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError, ValueError):
        return False


def jwt_signing_key(settings: Settings) -> str:
    secret = settings.jwt_secret_key
    if not secret or len(secret) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
    return secret


def create_access_token(user_id: str, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,  # Only immutable user ID; never put passwords in a JWT.
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_token_minutes),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "type": "access",
    }
    return jwt.encode(payload, jwt_signing_key(settings), algorithm=JWT_ALGORITHM)


def decode_access_token(token: str, settings: Settings) -> str:
    """Return subject user ID only after signature, expiry, audience, issuer checks."""
    data = jwt.decode(
        token,
        jwt_signing_key(settings),
        algorithms=[JWT_ALGORITHM],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
        options={"require": ["sub", "exp", "iat", "iss", "aud", "type"]},
    )
    if data.get("type") != "access" or not isinstance(data.get("sub"), str) or not data["sub"]:
        raise jwt.InvalidTokenError("Invalid access token")
    return data["sub"]


# A separate, short-lived-in-practice browser session. The cookie is HttpOnly;
# the browser never writes a JWT to localStorage. Expiry is configurable.
def create_session_token(user_id: str, settings: Settings) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({
        "sub": user_id, "iat": now,
        "exp": now + timedelta(hours=settings.browser_session_hours),
        "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "type": "browser_session",
    }, jwt_signing_key(settings), algorithm=JWT_ALGORITHM)


def decode_session_token(token: str, settings: Settings) -> str:
    payload = jwt.decode(token, jwt_signing_key(settings), algorithms=[JWT_ALGORITHM],
                         issuer=JWT_ISSUER, audience=JWT_AUDIENCE,
                         options={"require": ["sub", "exp", "iat", "iss", "aud", "type"]})
    if payload.get("type") != "browser_session" or not isinstance(payload.get("sub"), str) or not payload["sub"]:
        raise jwt.InvalidTokenError("Invalid browser session")
    return payload["sub"]
