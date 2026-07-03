from datetime import datetime, timezone
from typing import Optional
from src.db.database import supabase_admin
from src.models.user import User

TABLE = "users"

def _row_to_user(row: dict) -> User:
    """Map Supabase row (ins_user_* keys) → User model."""
    return User.model_validate(row)

async def create_user(data: dict) -> User:
    """Insert a new user row. data must use ins_user_* keys."""
    res = supabase_admin.table(TABLE).insert(data).execute()
    return _row_to_user(res.data[0])

async def get_user_by_email(email: str) -> Optional[User]:
    res = (
        supabase_admin.table(TABLE)
        .select("*")
        .eq("ins_user_email", email)
        .is_("ins_user_deleted_at", "null")
        .execute()                          # returns list, no crash on 0 rows
    )
    return _row_to_user(res.data[0]) if res.data else None
async def get_user_by_mobile(mobile: str) -> Optional[User]:
    res = (
        supabase_admin.table(TABLE)
        .select("*")
        .eq("ins_user_mobile", mobile)
        .is_("ins_user_deleted_at", "null")
        .execute()
    )
    return _row_to_user(res.data[0]) if res.data else None
async def get_user_by_id(user_id: str) -> Optional[User]:
    res = (
        supabase_admin.table(TABLE)
        .select("*")
        .eq("id", user_id)
        .is_("ins_user_deleted_at", "null")
        .execute()
    )
    return _row_to_user(res.data[0]) if res.data else None

async def update_user(user_id: str, data: dict) -> User:
    """Update user. data must use ins_user_* keys."""
    data["ins_user_updated_at"] = datetime.now(timezone.utc).isoformat()
    res = (
        supabase_admin.table(TABLE)
        .update(data)
        .eq("id", user_id)
        .execute()
    )
    return _row_to_user(res.data[0])

async def soft_delete_user(user_id: str) -> None:
    supabase_admin.table(TABLE).update(
        {"ins_user_deleted_at": datetime.now(timezone.utc).isoformat()}
    ).eq("id", user_id).execute()