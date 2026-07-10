
from fastapi import APIRouter, Body, Depends, HTTPException, status
from redis.asyncio import Redis
from src.cache.redis_client import get_redis
from src.db.repositories import user_repo
from src.middleware.auth import get_current_user
from src.models.user import (
    UpdateLocationRequest,
    UpdatePermissionsRequest, UpdateSettingsRequest,
    UserResponse,
)
router = APIRouter(prefix="/users", tags=["Users"])


# ── GET /users/me ────────────────────────────────────────────────────────────
@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    user = await user_repo.get_user_by_id(current_user["sub"])
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return UserResponse(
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
        user_smart_suggestions=user.user_smart_suggestions,
        user_personalization=user.user_personalization,
        user_auto_booking=user.user_auto_booking,
        user_conversation_memory=user.user_conversation_memory,
        user_dark_mode=user.user_dark_mode,
        user_language=user.user_language,
        user_region=user.user_region,
        user_booking_updates=user.user_booking_updates,
        user_promotional_offers=user.user_promotional_offers,
        user_ai_recommendations=user.user_ai_recommendations,
    )


# ── PATCH /users/me ──────────────────────────────────────────────────────────
@router.patch("/me", response_model=UserResponse)
async def update_me(
    body: dict,                              # flexible — only send fields to update
    current_user: dict = Depends(get_current_user),
):
    allowed = {"user_name", "user_email", "user_mobile"}
    update_data = {f"ins_{k}": v for k, v in body.items() if k in allowed}
    if not update_data:
        raise HTTPException(status_code=400, detail="No valid fields to update")
    user = await user_repo.update_user(current_user["sub"], update_data)
    return UserResponse(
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
        user_smart_suggestions=user.user_smart_suggestions,
        user_personalization=user.user_personalization,
        user_auto_booking=user.user_auto_booking,
        user_conversation_memory=user.user_conversation_memory,
        user_dark_mode=user.user_dark_mode,
        user_language=user.user_language,
        user_region=user.user_region,
        user_booking_updates=user.user_booking_updates,
        user_promotional_offers=user.user_promotional_offers,
        user_ai_recommendations=user.user_ai_recommendations,
    )
# ── PATCH /users/me/location ─────────────────────────────────────────────────
@router.patch("/me/location", response_model=UserResponse)
async def update_location(
    body: UpdateLocationRequest,
    current_user: dict = Depends(get_current_user),
):
    update_data = body.model_dump(exclude_none=True)
    # Map Python names → DB column names
    db_data = {f"ins_{k}": v for k, v in update_data.items()}
    user = await user_repo.update_user(current_user["sub"], db_data)
    return UserResponse(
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
        user_smart_suggestions=user.user_smart_suggestions,
        user_personalization=user.user_personalization,
        user_auto_booking=user.user_auto_booking,
        user_conversation_memory=user.user_conversation_memory,
        user_dark_mode=user.user_dark_mode,
        user_language=user.user_language,
        user_region=user.user_region,
        user_booking_updates=user.user_booking_updates,
        user_promotional_offers=user.user_promotional_offers,
        user_ai_recommendations=user.user_ai_recommendations,
    )
# ── PATCH /users/me/permissions ──────────────────────────────────────────────
@router.patch("/me/permissions", response_model=UserResponse)
async def update_permissions(
    body: UpdatePermissionsRequest, UpdateSettingsRequest,
    current_user: dict = Depends(get_current_user),
):
    update_data = body.model_dump(exclude_none=True)
    db_data = {f"ins_{k}": v for k, v in update_data.items()}
    user = await user_repo.update_user(current_user["sub"], db_data)
    return UserResponse(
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
        user_smart_suggestions=user.user_smart_suggestions,
        user_personalization=user.user_personalization,
        user_auto_booking=user.user_auto_booking,
        user_conversation_memory=user.user_conversation_memory,
        user_dark_mode=user.user_dark_mode,
        user_language=user.user_language,
        user_region=user.user_region,
        user_booking_updates=user.user_booking_updates,
        user_promotional_offers=user.user_promotional_offers,
        user_ai_recommendations=user.user_ai_recommendations,
    )
# ── PATCH /users/me/services ─────────────────────────────────────────────────
@router.patch("/me/services", response_model=UserResponse)
async def update_services(
    services: list[str] = Body(...),
    current_user: dict = Depends(get_current_user),
):
    user = await user_repo.update_user(
        current_user["sub"],
        {"ins_user_services_selection_list": services},
    )
    return UserResponse(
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
        user_smart_suggestions=user.user_smart_suggestions,
        user_personalization=user.user_personalization,
        user_auto_booking=user.user_auto_booking,
        user_conversation_memory=user.user_conversation_memory,
        user_dark_mode=user.user_dark_mode,
        user_language=user.user_language,
        user_region=user.user_region,
        user_booking_updates=user.user_booking_updates,
        user_promotional_offers=user.user_promotional_offers,
        user_ai_recommendations=user.user_ai_recommendations,
    )
# ── DELETE /users/me ─────────────────────────────────────────────────────────
@router.delete("/me", status_code=status.HTTP_200_OK)
async def delete_me(
    current_user: dict = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
):
    await user_repo.soft_delete_user(current_user["sub"])
    # Revoke Redis session immediately
    await redis.delete(f"session:{current_user['sub']}")
    await redis.delete(f"refresh:{current_user['sub']}")
    return {"message": "Account deleted successfully"}


