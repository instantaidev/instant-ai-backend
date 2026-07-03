from supabase import create_client, Client
from src.config import settings

# Anon client — for Supabase Auth operations (OTP send/verify)
supabase: Client = create_client(settings.supabase_url, settings.supabase_anon_key)
# Admin client — for direct table read/write with full access
supabase_admin: Client = create_client(settings.supabase_url, settings.supabase_service_role_key)