import math
import os
from dataclasses import dataclass

from dotenv import load_dotenv

from app.demo_mode import check_demo_mode, demo_mode_requested, fake_gemini_requested

load_dotenv()

# The only project where the staging-only settings may be on. Naming the one safe
# project, rather than production, means an unexpected project ID is refused too.
STAGING_PROJECT_ID = "yns-interview-staging"
# Each score is saved with the model's name, so simulated ones must carry this one.
SIMULATED_MODEL = "simulated"


def _attempt_score_variation() -> float | None:
    value = os.getenv("ATTEMPT_SCORE_VARIATION", "").strip()
    return float(value) if value else None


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
    # Gemini calls in flight at once in this process. Half of the API's 40 threads.
    gemini_max_concurrent: int = int(os.getenv("GEMINI_MAX_CONCURRENT", "20"))
    # Per student, per hour. See app/services/rate_limits.py.
    job_import_hourly_limit: int = int(os.getenv("JOB_IMPORT_HOURLY_LIMIT", "20"))
    resume_hourly_limit: int = int(os.getenv("RESUME_HOURLY_LIMIT", "10"))
    # Database connections each process keeps, and how many more it may open.
    db_pool_size: int = int(os.getenv("DB_POOL_SIZE", "5"))
    db_max_overflow: int = int(os.getenv("DB_MAX_OVERFLOW", "10"))
    otp_bypass: bool = os.getenv("OTP_BYPASS", "false").lower() == "true"
    # The local demo only. See app/demo_mode.py.
    demo_mode: bool = demo_mode_requested()
    # Staging only, for the scaling tests: simulated replies instead of Gemini's.
    fake_gemini: bool = fake_gemini_requested()
    # Staging only, for the recovery drill: see app/worker.py.
    worker_exit_after_claim: bool = (
        os.getenv("WORKER_EXIT_AFTER_CLAIM", "false").lower() == "true"
    )
    # "direct" scores answers in the API. "queue" hands them to app/worker.py
    # through Cloud Tasks, and needs the three settings below it.
    scoring_mode: str = os.getenv("SCORING_MODE", "direct")
    # projects/P/locations/L/queues/scoring
    scoring_queue: str = os.getenv("SCORING_QUEUE", "")
    # Optional: a queue of their own for reports, in the same form. Unset, they share it.
    report_queue: str = os.getenv("REPORT_QUEUE", "")
    # The worker's base URL, which is also the audience of each task's token.
    scoring_worker_url: str = os.getenv("SCORING_WORKER_URL", "")
    # The service account Cloud Tasks signs in to the worker as.
    scoring_caller_account: str = os.getenv("SCORING_CALLER_ACCOUNT", "")
    # Until normal score variation is measured, comparisons show feedback only.
    attempt_score_variation: float | None = _attempt_score_variation()

    def __post_init__(self) -> None:
        check_demo_mode(self.demo_mode, self.gcp_project_id, self.database_url)
        variation = self.attempt_score_variation
        if variation is not None and (not math.isfinite(variation) or variation < 0):
            raise RuntimeError("ATTEMPT_SCORE_VARIATION must be finite and nonnegative.")
        for name, value in (
            ("GEMINI_MAX_CONCURRENT", self.gemini_max_concurrent),
            ("JOB_IMPORT_HOURLY_LIMIT", self.job_import_hourly_limit),
            ("RESUME_HOURLY_LIMIT", self.resume_hourly_limit),
            # SQLAlchemy reads a size of 0 as no limit at all.
            ("DB_POOL_SIZE", self.db_pool_size),
        ):
            if value < 1:
                raise RuntimeError(f"{name} must be at least 1.")
        if self.db_max_overflow < 0:
            raise RuntimeError("DB_MAX_OVERFLOW must be 0 or more.")
        for name, is_on in (
            ("OTP_BYPASS", self.otp_bypass),
            ("FAKE_GEMINI", self.fake_gemini),
            ("WORKER_EXIT_AFTER_CLAIM", self.worker_exit_after_claim),
        ):
            if is_on and self.gcp_project_id != STAGING_PROJECT_ID:
                raise RuntimeError(
                    f"{name} is only allowed in {STAGING_PROJECT_ID}. Turn it off to start."
                )
        # gcp_project_id defaults to staging, so a forgotten project would pass the check above.
        if (self.fake_gemini or self.worker_exit_after_claim) and not os.getenv("GCP_PROJECT_ID"):
            raise RuntimeError("FAKE_GEMINI and WORKER_EXIT_AFTER_CLAIM need GCP_PROJECT_ID to be set.")
        if self.fake_gemini and self.gemini_model != SIMULATED_MODEL:
            raise RuntimeError(
                f"FAKE_GEMINI also needs GEMINI_MODEL={SIMULATED_MODEL}, or made-up scores "
                "would be saved as a real model's."
            )
        if self.scoring_mode not in ("direct", "queue"):
            raise RuntimeError("SCORING_MODE must be 'direct' or 'queue'.")
        if self.scoring_mode == "queue":
            needed = {
                "SCORING_QUEUE": self.scoring_queue,
                "SCORING_WORKER_URL": self.scoring_worker_url,
                "SCORING_CALLER_ACCOUNT": self.scoring_caller_account,
            }
            missing = [name for name, value in needed.items() if not value.strip()]
            if missing:
                raise RuntimeError(f"SCORING_MODE=queue also needs {', '.join(missing)}.")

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
