from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from redis.asyncio import Redis

from src.cache.redis_client import get_redis
from src.config import settings

_bearer = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    redis: Redis = Depends(get_redis),
) -> dict:
    """
    Two-step JWT validation:
      1. Verify JWT signature + expiry (no I/O — rejects forged tokens instantly)
      2. Check Redis session (rejects valid-but-revoked tokens after logout)
    """
    token = credentials.credentials

    # Step 1 — crypto validation
    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not an access token",
        )

    user_id = payload["sub"]

    # Step 2 — Redis session validation
    stored_token = await redis.get(f"session:{user_id}")
    if stored_token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please login again.",
        )
    if stored_token != token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session superseded by a newer login. Please login again.",
        )

    return payload   # {"sub": user_id, "mobile": ..., "name": ..., "type": "access"}