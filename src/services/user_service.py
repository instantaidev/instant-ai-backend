import random
import string
from datetime import datetime, timedelta, timezone

from jose import jwt, JWTError
# from passlib.context import CryptContext
from redis.asyncio import Redis

from src.config import settings
from src.db.database import supabase
from src.db.repositories import user_repo
from src.models.user import (
    RegisterRequest, TokenResponse, User, UserResponse
)

# _pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Replace with this
import bcrypt as _bcrypt_lib


# ── Helpers ──────────────────────────────────────────────────────────────────
def _hash(value: str) -> str:
    return _bcrypt_lib.hashpw(value.encode(), _bcrypt_lib.gensalt()).decode()


def _verify(plain: str, hashed: str) -> bool:
    return _bcrypt_lib.checkpw(plain.encode(), hashed.encode())


def _generate_otp(length: int = 6) -> str:
    return "".join(random.choices(string.digits, k=length))


def _create_jwt(user_id: str, mobile: str, name: str, token_type: str, expires: timedelta) -> str:
    payload = {
        "sub": user_id,
        "mobile": mobile,
        "name": name,
        "type": token_type,
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + expires,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def _build_token_response(user: User) -> TokenResponse:
    access_delta = timedelta(minutes=settings.jwt_access_token_expire_minutes)
    refresh_delta = timedelta(days=settings.jwt_refresh_token_expire_days)

    access_token = _create_jwt(user.id, user.user_mobile, user.user_name, "access", access_delta)
    refresh_token = _create_jwt(user.id, user.user_mobile, user.user_name, "refresh", refresh_delta)

    user_resp = UserResponse(
        id=user.id,
        user_name=user.user_name,
        user_email=user.user_email,
        user_mobile=user.user_mobile,
        user_location=user.user_location,
        user_latitude=user.user_latitude,
        user_longitude=user.user_longitude,
        user_contacts_access=user.user_contacts_access,
        user_voice_access=user.user_voice_access,
        user_notification_access=user.user_notification_access,
        user_location_access=user.user_location_access,
        user_services_selection_list=user.user_services_selection_list,
        user_channel=user.user_channel,
        user_created_at=user.user_created_at,
    )

    return TokenResponse(
        user_auth_token=access_token,
        user_refresh_token=refresh_token,
        expires_in=int(access_delta.total_seconds()),
        user=user_resp,
    )


# ── Redis Session Helpers ────────────────────────────────────────────────────

async def _store_session(user_id: str, access_token: str, refresh_token: str, redis: Redis) -> None:
    await redis.setex(
        f"session:{user_id}",
        settings.jwt_access_token_expire_minutes * 60,
        access_token,
    )
    await redis.setex(
        f"refresh:{user_id}",
        settings.jwt_refresh_token_expire_days * 86400,
        refresh_token,
    )


async def _revoke_session(user_id: str, redis: Redis) -> None:
    await redis.delete(f"session:{user_id}")
    await redis.delete(f"refresh:{user_id}")


# ── Auth Operations ──────────────────────────────────────────────────────────

async def register(body: RegisterRequest) -> dict:
    """
    1. Hash password
    2. Create user row in DB
    3. Generate OTP, hash it, store with expiry
    4. Send OTP via Supabase SMS
    """
    existing = await user_repo.get_user_by_email(body.user_email)
    if existing:
        raise ValueError("Email already registered")

    existing_mobile = await user_repo.get_user_by_mobile(body.user_mobile)
    if existing_mobile:
        raise ValueError("Mobile number already registered")

    otp = _generate_otp()
    otp_expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    # Build DB payload using alias (ins_user_* keys)
    payload = {
        "ins_user_name": body.user_name,
        "ins_user_email": body.user_email,
        "ins_user_password": _hash(body.user_password),
        "ins_user_otp": _hash(otp),
        "ins_user_otp_expires_at": otp_expires_at.isoformat(),
        "ins_user_mobile": body.user_mobile,
        "ins_user_channel": body.user_channel,
    }

    await user_repo.create_user(payload)

    # Send OTP via Supabase SMS (requires SMS provider configured in Supabase dashboard)
    # supabase.auth.sign_in_with_otp({"phone": body.user_mobile})
    if settings.app_env == "development":
        return {"message": "OTP sent to your mobile number", "dev_otp": otp}

    return {"message": "OTP sent to your mobile number"}


async def verify_otp(mobile: str, otp: str, redis: Redis) -> TokenResponse:
    """
    1. Fetch user by mobile
    2. Verify OTP hash + expiry
    3. Clear OTP from DB
    4. Issue JWT, store in Redis + DB
    """
    user = await user_repo.get_user_by_mobile(mobile)
    if not user:
        raise ValueError("Mobile number not registered")

    if not user.user_otp or not user.user_otp_expires_at:
        raise ValueError("No OTP found. Please request a new one.")

    if datetime.now(timezone.utc) > user.user_otp_expires_at.replace(tzinfo=timezone.utc):
        raise ValueError("OTP has expired. Please request a new one.")

    if not _verify(otp, user.user_otp):
        raise ValueError("Invalid OTP")

    tokens = _build_token_response(user)

    # Clear OTP, store tokens in DB
    await user_repo.update_user(user.id, {
        "ins_user_otp": None,
        "ins_user_otp_expires_at": None,
        "ins_user_auth_token": tokens.user_auth_token,
        "ins_user_refresh_token": tokens.user_refresh_token,
    })

    # Store in Redis
    await _store_session(user.id, tokens.user_auth_token, tokens.user_refresh_token, redis)

    return tokens


async def login(email: str, password: str, redis: Redis) -> TokenResponse:
    """Email + password login."""
    user = await user_repo.get_user_by_email(email)
    if not user or not _verify(password, user.user_password):
        raise ValueError("Invalid email or password")

    tokens = _build_token_response(user)

    await user_repo.update_user(user.id, {
        "ins_user_auth_token": tokens.user_auth_token,
        "ins_user_refresh_token": tokens.user_refresh_token,
    })

    await _store_session(user.id, tokens.user_auth_token, tokens.user_refresh_token, redis)

    return tokens


async def refresh_token(refresh_token_str: str, redis: Redis) -> TokenResponse:
    """Validate refresh token against Redis, issue new access token."""
    try:
        payload = jwt.decode(
            refresh_token_str,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError:
        raise ValueError("Invalid or expired refresh token")

    if payload.get("type") != "refresh":
        raise ValueError("Not a refresh token")

    user_id = payload["sub"]

    # Must match what is stored in Redis
    stored = await redis.get(f"refresh:{user_id}")
    if stored != refresh_token_str:
        raise ValueError("Refresh token is invalid or already used")

    user = await user_repo.get_user_by_id(user_id)
    if not user:
        raise ValueError("User not found")

    tokens = _build_token_response(user)

    # Reset session with new access token (keep same refresh token)
    await redis.setex(
        f"session:{user_id}",
        settings.jwt_access_token_expire_minutes * 60,
        tokens.user_auth_token,
    )
    await user_repo.update_user(user_id, {"ins_user_auth_token": tokens.user_auth_token})

    return tokens


async def logout(user_id: str, redis: Redis) -> None:
    """Revoke session from Redis and clear tokens in DB."""
    await _revoke_session(user_id, redis)
    await user_repo.update_user(user_id, {
        "ins_user_auth_token": None,
        "ins_user_refresh_token": None,
    })