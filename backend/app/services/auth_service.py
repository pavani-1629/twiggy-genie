"""Authentication, password hashing, JWT, and user-resolution services.

SECURITY:
- Uses bcrypt directly (avoids passlib/bcrypt>=4.1 incompatibility).
- Never logs or prints passwords, hashes, or JWT signing secrets.
- Always derives user identity from verified JWT `sub` claim.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import ExpiredSignatureError, JWTError, jwt
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Restaurant, User
from app.services.allergens import normalize_allergens, normalize_diet

PLACEHOLDER_JWT_SECRET = "replace-with-a-strong-random-secret"


class AuthenticationError(Exception):
    """Raised when credentials or bearer tokens cannot be verified."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def _get_jwt_config() -> tuple[str, str, int]:
    cfg = get_settings()
    secret = cfg.jwt_secret_key.strip()
    if not secret:
        raise RuntimeError(
            "JWT_SECRET_KEY is not configured. Set a strong random secret in backend/.env."
        )
    if cfg.app_env.lower() == "production" and secret == PLACEHOLDER_JWT_SECRET:
        raise RuntimeError(
            "JWT_SECRET_KEY is still using the example placeholder value in production."
        )
    return secret, cfg.jwt_algorithm, cfg.jwt_expire_minutes


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt with a fresh salt."""
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password must be at most 72 UTF-8 bytes.")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str | None) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    if not password_hash:
        return False
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    try:
        return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    user_id: uuid.UUID,
    *,
    is_eval_user: bool = False,
    expires_delta: timedelta | None = None,
) -> str:
    """Issue a signed JWT containing the authenticated user's UUID in `sub`."""
    secret, algorithm, default_expire_minutes = _get_jwt_config()
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta if expires_delta is not None else timedelta(minutes=default_expire_minutes))

    payload = {
        "sub": str(user_id),
        "eval": bool(is_eval_user),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, secret, algorithm=algorithm)


def decode_access_token(token: str) -> dict:
    """Decode and strictly verify a JWT access token."""
    if not token or not token.strip():
        raise AuthenticationError("Authentication token is missing.")
    secret, algorithm, _ = _get_jwt_config()
    try:
        payload = jwt.decode(
            token.strip(),
            secret,
            algorithms=[algorithm],
            options={"require_sub": True, "require_exp": True},
        )
    except ExpiredSignatureError as exc:
        raise AuthenticationError("Authentication token has expired.") from exc
    except JWTError as exc:
        raise AuthenticationError("Invalid authentication token.") from exc

    sub = payload.get("sub")
    if not isinstance(sub, str):
        raise AuthenticationError("Invalid token subject claim.")
    try:
        uuid.UUID(sub)
    except ValueError as exc:
        raise AuthenticationError("Invalid token subject identifier.") from exc

    return payload


def resolve_user_from_token(token: str, db: Session) -> User:
    """Verify a bearer token and load the corresponding User from the database.

    Reusable by both FastAPI REST dependencies and the MCP server (M4).
    """
    payload = decode_access_token(token)
    user_uuid = uuid.UUID(payload["sub"])
    user = db.get(User, user_uuid)
    if user is None:
        raise AuthenticationError("Authenticated user no longer exists.")
    return user


def get_city_centroid(db: Session, city: str) -> tuple[float | None, float | None]:
    """Compute average (lat, lng) for a city from seeded restaurants."""
    row = db.execute(
        select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(
            func.lower(Restaurant.city) == city.strip().lower()
        )
    ).one_or_none()
    if row is None or row[0] is None or row[1] is None:
        return None, None
    return round(float(row[0]), 6), round(float(row[1]), 6)


def create_registered_user(
    db: Session,
    *,
    email: str,
    password: str,
    name: str | None = None,
    city: str | None = None,
    address: str | None = None,
    lat: float | None = None,
    lng: float | None = None,
    diet: str = "nonveg",
    allergens: list[str] | None = None,
    default_budget: int | None = None,
) -> User:
    """Create and persist a registered (email/password) user."""
    normalized_email = email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise ValueError("EMAIL_EXISTS")

    resolved_lat, resolved_lng = lat, lng
    if city and (resolved_lat is None or resolved_lng is None):
        centroid_lat, centroid_lng = get_city_centroid(db, city)
        if resolved_lat is None:
            resolved_lat = centroid_lat
        if resolved_lng is None:
            resolved_lng = centroid_lng

    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        name=name.strip() if name else None,
        city=city.strip() if city else None,
        address=address.strip() if address else None,
        lat=resolved_lat,
        lng=resolved_lng,
        diet=normalize_diet(diet),
        allergens=normalize_allergens(allergens or []),
        default_budget=default_budget,
        is_eval_user=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, *, email: str, password: str) -> User:
    """Authenticate a registered user by email and password."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or user.is_eval_user or not verify_password(password, user.password_hash):
        raise AuthenticationError("Invalid email or password.")
    return user


def create_eval_user(
    db: Session,
    *,
    diet: str,
    allergens: list[str],
    city: str,
    budget: int,
) -> tuple[User, str]:
    """Create a fresh isolated evaluation user and issue a usable bearer JWT."""
    cleaned_city = city.strip()
    centroid_lat, centroid_lng = get_city_centroid(db, cleaned_city)

    user = User(
        email=None,
        password_hash=None,
        name=f"Eval User ({cleaned_city})",
        city=cleaned_city,
        address=f"{cleaned_city} (Default Delivery Address)",
        lat=centroid_lat,
        lng=centroid_lng,
        diet=normalize_diet(diet),
        allergens=normalize_allergens(allergens),
        default_budget=budget,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, is_eval_user=True)
    return user, token
