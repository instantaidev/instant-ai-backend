from fastapi import APIRouter, Depends, HTTPException, status
from redis.asyncio import Redis

from src.cache.redis_client import get_redis
from src.middleware.auth import get_current_user
from src.models.user import (
    LoginRequest, RefreshRequest, RegisterRequest,
    TokenResponse, VerifyOTPRequest,
)
from src.services import user_service

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", status_code=status.HTTP_200_OK)
async def register(body: RegisterRequest):
    try:
        return await user_service.register(body)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post("/verify-otp", response_model=TokenResponse)
async def verify_otp(body: VerifyOTPRequest, redis: Redis = Depends(get_redis)):
    try:
        return await user_service.verify_otp(body.user_mobile, body.user_otp, redis)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, redis: Redis = Depends(get_redis)):
    try:
        return await user_service.login(body.user_email, body.user_password, redis)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, redis: Redis = Depends(get_redis)):
    try:
        return await user_service.refresh_token(body.user_refresh_token, redis)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(e))


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    current_user: dict = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
):
    await user_service.logout(current_user["sub"], redis)
    return {"message": "Logged out successfully"}