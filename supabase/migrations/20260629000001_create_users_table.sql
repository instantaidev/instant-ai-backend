-- =============================================================================
-- Migration: 001_create_users_table
-- Description: Creates the users table with all profile, permission,
--              auth token, and soft-delete fields.
-- =============================================================================

CREATE TABLE IF NOT EXISTS public.users (
    id                              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ins_user_name                   TEXT NOT NULL,
    ins_user_email                  TEXT UNIQUE NOT NULL,
    ins_user_password               TEXT NOT NULL,
    ins_user_otp                    TEXT,
    ins_user_otp_expires_at         TIMESTAMPTZ,
    ins_user_mobile                 TEXT UNIQUE NOT NULL,
    ins_user_created_at             TIMESTAMPTZ DEFAULT now(),
    ins_user_updated_at             TIMESTAMPTZ DEFAULT now(),
    ins_user_location               TEXT,
    ins_user_latitude               DOUBLE PRECISION,
    ins_user_longitude              DOUBLE PRECISION,
    ins_user_contacts_access        BOOLEAN DEFAULT FALSE,
    ins_user_voice_access           BOOLEAN DEFAULT FALSE,
    ins_user_notification_access    BOOLEAN DEFAULT FALSE,
    ins_user_location_access        BOOLEAN DEFAULT FALSE,
    ins_user_services_selection_list TEXT[] DEFAULT '{}',
    ins_user_channel                TEXT DEFAULT 'mobile_app',
    ins_user_auth_token             TEXT,
    ins_user_refresh_token          TEXT,
    ins_user_deleted_at             TIMESTAMPTZ
);

-- Auto-update ins_user_updated_at on every row change
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.ins_user_updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_users_updated_at
BEFORE UPDATE ON public.users
FOR EACH ROW EXECUTE FUNCTION update_updated_at();