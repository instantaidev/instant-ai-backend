from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve .env from project root regardless of working directory
_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",          # silently ignore any .env vars not declared here
    )

    # ── App ──────────────────────────────────────────────────────────
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_env: str = "development"
    app_version: str = "0.1.0"
    secret_key: str = "dev-secret-key-change-in-production"

    # ── Supabase ─────────────────────────────────────────────────────
    supabase_url: str = "http://127.0.0.1:54321"
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""
    database_url: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:54324/postgres"
    database_pool_url: str = "postgresql+asyncpg://postgres:postgres@127.0.0.1:54324/postgres"

    # ── Redis ────────────────────────────────────────────────────────
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_db: int = 0
    redis_url: str = "redis://localhost:6379/0"

    # ── Kafka ────────────────────────────────────────────────────────
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_consumer_group_id: str = "instant-ai-backend"
    kafka_security_protocol: str = "PLAINTEXT"
    kafka_sasl_username: str = ""
    kafka_sasl_password: str = ""

    # ── ELK ──────────────────────────────────────────────────────────
    elasticsearch_host: str = "http://localhost:9200"
    elasticsearch_username: str = "elastic"
    elasticsearch_password: str = ""
    elasticsearch_index_prefix: str = "instant-ai"
    logstash_host: str = "localhost"
    logstash_port: int = 5044
    kibana_host: str = "http://localhost:5601"

    # ── MongoDB ──────────────────────────────────────────────────────
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "instant_ai"
    mongo_username: str = ""
    mongo_password: str = ""

    # ── Google / Gemini Live ─────────────────────────────────────────
    google_application_credentials: str = "./credentials/gcp-key.json"
    google_cloud_project: str = ""
    gemini_model: str = "gemini-2.0-flash-live-001"

    # ── OpenAI ───────────────────────────────────────────────────────
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"

    # ── LangSmith ────────────────────────────────────────────────────
    langchain_tracing_v2: bool = True
    langchain_api_key: str = ""
    langchain_project: str = "instant-ai-irctc"

    # ── AgentOps ─────────────────────────────────────────────────────
    agentops_api_key: str = ""

    # ── IRCTC ────────────────────────────────────────────────────────
    rapidapi_key: str = ""
    rapidapi_irctc_host: str = "irctc1.p.rapidapi.com"
    irctc_username: str = ""
    irctc_password: str = ""
    two_captcha_api_key: str = ""

    # ── Payment ──────────────────────────────────────────────────────
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = ""

    # ── Notifications ────────────────────────────────────────────────
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""
    sendgrid_api_key: str = ""
    email_from: str = "noreply@instant-ai.in"

    # ── JWT ──────────────────────────────────────────────────────────
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60
    jwt_refresh_token_expire_days: int = 30


settings = Settings()
