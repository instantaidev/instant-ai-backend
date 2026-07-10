-- =============================================================================
-- Migration: 002_add_settings_to_users
-- Description: Adds user preferences and settings columns to the users table
-- =============================================================================

ALTER TABLE public.users
    ADD COLUMN IF NOT EXISTS ins_user_smart_suggestions BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS ins_user_personalization BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS ins_user_auto_booking BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS ins_user_conversation_memory BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS ins_user_dark_mode TEXT DEFAULT 'System',
    ADD COLUMN IF NOT EXISTS ins_user_language TEXT DEFAULT 'English (US)',
    ADD COLUMN IF NOT EXISTS ins_user_region TEXT DEFAULT 'United States',
    ADD COLUMN IF NOT EXISTS ins_user_booking_updates BOOLEAN DEFAULT TRUE,
    ADD COLUMN IF NOT EXISTS ins_user_promotional_offers BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS ins_user_ai_recommendations BOOLEAN DEFAULT TRUE;
