"""Application configuration loaded from environment variables and .env."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent.parent
ENV_FILE = BASE_DIR / ".env"


class Settings(BaseSettings):
    """Runtime settings for CrowdRescue backend."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE) if ENV_FILE.exists() else None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "CrowdRescue"
    APP_ENV: str = "development"
    APP_DEBUG: bool = False
    SECRET_KEY: str = "crowdrescue-dev-secret-key-change-in-production-64chars"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'backend' / 'crowdrescue.db').as_posix()}"

    SEED_ADMIN_USERNAME: str = "superadmin"
    SEED_ADMIN_PASSWORD: str = "CrowdRescue@2026!"
    SEED_ADMIN_EMAIL: str = "admin@crowdrescue.local"

    YOLO_DETECTION_MODEL: str = "yolo11n.pt"
    YOLO_POSE_MODEL: str = "yolo11n-pose.pt"
    AI_CONFIDENCE_THRESHOLD: float = 0.40
    AI_DEVICE: str = "auto"
    FRAME_PROCESS_WIDTH: int = 640
    FRAME_PROCESS_HEIGHT: int = 360
    AI_INFERENCE_INTERVAL_MS: int = 120

    ALERT_COOLDOWN_SECONDS: int = 60
    ALERT_ESCALATION_SECONDS: int = 300

    # Email SMTP
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = "alerts@crowdrescue.local"
    SMTP_FROM_NAME: str = "CrowdRescue Emergency Ops"
    SMTP_USE_TLS: bool = True

    # SMS (Twilio)
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""

    # Optional WhatsApp Business Cloud API
    WHATSAPP_API_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_API_VERSION: str = "v20.0"

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def is_smtp_configured(self) -> bool:
        return bool(self.SMTP_HOST and self.SMTP_FROM_EMAIL)

    @property
    def is_sms_configured(self) -> bool:
        return bool(self.TWILIO_ACCOUNT_SID and self.TWILIO_AUTH_TOKEN and self.TWILIO_FROM_NUMBER)

    @property
    def is_whatsapp_configured(self) -> bool:
        return bool(self.WHATSAPP_API_TOKEN and self.WHATSAPP_PHONE_NUMBER_ID)


@lru_cache()
def get_settings() -> Settings:
    return Settings()
