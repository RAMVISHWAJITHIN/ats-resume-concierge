"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()
os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "False")


class AgentConfig(BaseSettings):
    """Runtime configuration. Secrets come only from the environment."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Gemini
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    model: str = Field(default="gemini-3.5-flash-lite", alias="GEMINI_MODEL")
    gemini_fallback_model: str = Field(default="gemini-flash-lite-latest", alias="GEMINI_FALLBACK_MODEL")
    gemini_timeout_seconds: float = Field(default=60.0, alias="GEMINI_TIMEOUT_SECONDS")
    gemini_max_retries: int = Field(default=3, alias="GEMINI_MAX_RETRIES")
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-20b", alias="GROQ_MODEL")

    # Product
    app_name: str = "ATS Resume Concierge"
    prompt_version: str = Field(default="2026-12-29.1", alias="PROMPT_VERSION")
    public_base_url: str = Field(default="", alias="PUBLIC_BASE_URL")
    cors_origins: str = Field(default="", alias="CORS_ORIGINS")
    cors_origin_regex: str = Field(default="", alias="CORS_ORIGIN_REGEX")
    render_external_url: str = Field(default="", alias="RENDER_EXTERNAL_URL")
    environment: str = Field(default="development", alias="ENVIRONMENT")

    # Limits
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, alias="MAX_UPLOAD_BYTES")
    max_request_bytes: int = Field(default=8 * 1024 * 1024, alias="MAX_REQUEST_BYTES")
    max_text_chars: int = Field(default=80_000, alias="MAX_TEXT_CHARS")
    max_iterations: int = Field(default=3, alias="MAX_OPTIMIZATION_ITERATIONS")
    target_ats_score: float = Field(default=90.0, alias="TARGET_ATS_SCORE")
    job_ttl_seconds: int = Field(default=3600, alias="JOB_TTL_SECONDS")
    temp_ttl_seconds: int = Field(default=1800, alias="TEMP_TTL_SECONDS")

    # Rate limits (per IP)
    rate_limit_per_minute: int = Field(default=20, alias="RATE_LIMIT_PER_MINUTE")
    rate_limit_poll_per_minute: int = Field(default=120, alias="RATE_LIMIT_POLL_PER_MINUTE")
    rate_limit_ai_per_hour: int = Field(default=12, alias="RATE_LIMIT_AI_PER_HOUR")

    # Security
    pii_redaction_enabled: bool = Field(default=True, alias="PII_REDACTION_ENABLED")
    injection_detection_enabled: bool = Field(default=True, alias="INJECTION_DETECTION_ENABLED")
    mcp_server_port: int = 8090

    # ATS weights (must sum to 100)
    weight_required_keywords: float = Field(default=25.0, alias="ATS_WEIGHT_REQUIRED_KEYWORDS")
    weight_technical_skills: float = Field(default=20.0, alias="ATS_WEIGHT_TECHNICAL_SKILLS")
    weight_experience: float = Field(default=20.0, alias="ATS_WEIGHT_EXPERIENCE")
    weight_projects: float = Field(default=15.0, alias="ATS_WEIGHT_PROJECTS")
    weight_education: float = Field(default=10.0, alias="ATS_WEIGHT_EDUCATION")
    weight_formatting: float = Field(default=10.0, alias="ATS_WEIGHT_FORMATTING")

    @property
    def gemini_configured(self) -> bool:
        return bool(self.google_api_key.strip())

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        if self.cors_origins.strip():
            return [item.strip() for item in self.cors_origins.split(",") if item.strip()]
        if self.environment == "development":
            return [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:8000",
                "http://127.0.0.1:8000",
            ]
        origins: list[str] = []
        if self.public_base_url:
            origins.append(self.public_base_url.rstrip("/"))
        if self.render_external_url:
            origins.append(self.render_external_url.rstrip("/"))
        return list(dict.fromkeys(origins))

    def ats_weights(self) -> dict[str, float]:
        weights = {
            "required_keywords": self.weight_required_keywords,
            "technical_skills": self.weight_technical_skills,
            "experience": self.weight_experience,
            "projects": self.weight_projects,
            "education": self.weight_education,
            "formatting": self.weight_formatting,
        }
        total = sum(weights.values())
        if total <= 0:
            raise ValueError("ATS weights must sum to a positive number")
        return {key: value * (100.0 / total) for key, value in weights.items()}


@lru_cache(maxsize=1)
def get_settings() -> AgentConfig:
    return AgentConfig()


# Backwards-compatible alias used by the original ADK agents.
config = get_settings()
