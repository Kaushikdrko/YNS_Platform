import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

# The only project where OTP_BYPASS may be on. Naming the one safe project,
# rather than production, means an unexpected project ID is refused too.
_OTP_BYPASS_PROJECT_ID = "yns-interview-staging"


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "")
    frontend_url: str = os.getenv("FRONTEND_URL", "http://localhost:3000")
    gcp_project_id: str = os.getenv("GCP_PROJECT_ID", "yns-interview-staging")
    gcp_location: str = os.getenv("GCP_LOCATION", "us")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_service_role_key: str = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
    # Local runs only: keep resume files in this folder instead of Supabase.
    resume_storage_dir: str = os.getenv("RESUME_STORAGE_DIR", "")
    resend_api_key: str = os.getenv("RESEND_API_KEY", "")
    otp_from_email: str = os.getenv("OTP_FROM_EMAIL", "YNS <onboarding@resend.dev>")
    voice_bucket: str = os.getenv("VOICE_BUCKET", "")
    # New interviews a student can start per day (US Central time).
    daily_session_limit: int = int(os.getenv("DAILY_SESSION_LIMIT", "10"))
    otp_bypass: bool = os.getenv("OTP_BYPASS", "false").lower() == "true"

    def __post_init__(self) -> None:
        if self.otp_bypass and self.gcp_project_id != _OTP_BYPASS_PROJECT_ID:
            raise RuntimeError(
                f"OTP_BYPASS is only allowed in {_OTP_BYPASS_PROJECT_ID}. "
                "Turn it off to start the API."
            )

    @property
    def cors_origins(self) -> list[str]:
        origins = [origin.strip() for origin in self.frontend_url.split(",") if origin.strip()]
        if any("localhost" in origin or "127.0.0.1" in origin for origin in origins):
            origins.extend(
                [
                    "http://localhost:3000",
                    "http://127.0.0.1:3000",
                    "http://localhost:3001",
                    "http://127.0.0.1:3001",
                ]
            )

        return sorted(set(origins)) or ["http://localhost:3000", "http://127.0.0.1:3000"]


settings = Settings()
