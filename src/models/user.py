from datetime import datetime
from pydantic import BaseModel, EmailStr, ConfigDict, Field, field_validator
import re
from typing import Optional

def _db_alias(field_name: str) -> str:
    """Maps Python field name → Supabase column name by adding 'ins_' prefix."""
    return f"ins_{field_name}"



# ── DB Entity — full user row ────────────────────────────────────────────────
class User(BaseModel):
    model_config = ConfigDict(
        alias_generator=_db_alias,
        populate_by_name=True,      # accept both user_name and ins_user_name
    )
    id: str
    user_name: str
    user_email: EmailStr
    user_password: str              # bcrypt hashed — never plaintext
    user_otp: Optional[str] = None  # bcrypt hashed OTP
    user_otp_expires_at: Optional[datetime] = None
    user_mobile: str
    user_created_at: Optional[datetime] = None
    user_updated_at: Optional[datetime] = None
    user_location: Optional[str] = None
    user_latitude: Optional[float] = None
    user_longitude: Optional[float] = None
    user_contacts_access: bool = False
    user_voice_access: bool = False
    user_notification_access: bool = False
    user_location_access: bool = False
    user_services_selection_list: list[str] = []
    user_channel: str = "mobile_app"
    user_auth_token: Optional[str] = None
    user_refresh_token: Optional[str] = None
    user_deleted_at: Optional[datetime] = None
    
    # AI Features & Settings
    user_smart_suggestions: bool = True
    user_personalization: bool = True
    user_auto_booking: bool = True
    user_conversation_memory: bool = True
    user_dark_mode: str = "System"
    user_language: str = "English (US)"
    user_region: str = "United States"
    user_booking_updates: bool = True
    user_promotional_offers: bool = False
    user_ai_recommendations: bool = True
    
    
# ── API Request Models ───────────────────────────────────────────────────────
class RegisterRequest(BaseModel):
    user_name: str
    user_email: EmailStr
    user_password: str
    user_mobile: str
    user_channel: str = "mobile_app"
    @field_validator("user_mobile")
    @classmethod
    def validate_mobile(cls, v: str) -> str:
        if not re.match(r"^\+[1-9]\d{7,14}$", v):
            raise ValueError("Mobile must be E.164 format e.g. +919876543210")
        return v
    @field_validator("user_password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        return v



class VerifyOTPRequest(BaseModel):
    user_mobile: str
    user_otp: str                   # raw 6-digit OTP from SMS
    
class LoginRequest(BaseModel):
    user_email: EmailStr
    user_password: str              # raw — compared against bcrypt hash
    
class RefreshRequest(BaseModel):
    user_refresh_token: str
    
class LogoutRequest(BaseModel):
    user_id: str
    

class UpdatePermissionsRequest(BaseModel):
    user_contacts_access: Optional[bool] = None
    user_voice_access: Optional[bool] = None
    user_notification_access: Optional[bool] = None
    user_location_access: Optional[bool] = None
    
    
class UpdateSettingsRequest(BaseModel):
    user_smart_suggestions: Optional[bool] = None
    user_personalization: Optional[bool] = None
    user_auto_booking: Optional[bool] = None
    user_conversation_memory: Optional[bool] = None
    user_dark_mode: Optional[str] = None
    user_language: Optional[str] = None
    user_region: Optional[str] = None
    user_booking_updates: Optional[bool] = None
    user_promotional_offers: Optional[bool] = None
    user_ai_recommendations: Optional[bool] = None
    
    
class UpdateLocationRequest(BaseModel):
    user_location: Optional[str] = None
    user_latitude: Optional[float] = None
    user_longitude: Optional[float] = None


# ── API Response Models (never expose password/OTP/tokens) ───────────────────
class UserResponse(BaseModel):
    id: str
    user_name: str
    user_email: EmailStr
    user_mobile: str
    user_location: Optional[str] = None
    user_latitude: Optional[float] = None
    user_longitude: Optional[float] = None
    user_contacts_access: bool
    user_voice_access: bool
    user_notification_access: bool
    user_location_access: bool
    user_services_selection_list: list[str]
    user_channel: str
    user_created_at: Optional[datetime] = None
    
    # AI Features & Settings
    user_smart_suggestions: bool
    user_personalization: bool
    user_auto_booking: bool
    user_conversation_memory: bool
    user_dark_mode: str
    user_language: str
    user_region: str
    user_booking_updates: bool
    user_promotional_offers: bool
    user_ai_recommendations: bool
    
    
class TokenResponse(BaseModel):
    user_auth_token: str
    user_refresh_token: str
    token_type: str = "bearer"
    expires_in: int                 # seconds until access token expires
    user: UserResponse