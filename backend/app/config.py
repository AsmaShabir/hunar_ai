
import os
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    BASE_DIR: Path = BASE_DIR
    PROJECT_NAME: str = "Hunar AI Backend"
    VERSION: str = "1.0.0"
    API_PREFIX: str = "/api/v1"

    # Environment Settings
    APP_ENV: str = os.getenv("APP_ENV", "development")
    IS_VERCEL: bool = os.getenv("VERCEL", "0") == "1"

    # Database Settings
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", "sqlite:///./hunar.db"
    )

    # Gemini AI Settings
    GOOGLE_API_KEY: str = os.getenv("GOOGLE_API_KEY", "")
    GEMINI_MODEL: str = os.getenv(
        "GEMINI_MODEL", "gemini-3.5-flash-lite"
    )
    GOOGLE_GENAI_USE_VERTEXAI: bool = (
        os.getenv("GOOGLE_GENAI_USE_VERTEXAI", "FALSE").upper()
        == "TRUE"
    )

    # Firebase Settings
    FIREBASE_PROJECT_ID: str = os.getenv(
        "FIREBASE_PROJECT_ID", "hunarai-256f6"
    )

    FIREBASE_SERVICE_ACCOUNT_JSON: Optional[str] = os.getenv(
        "FIREBASE_SERVICE_ACCOUNT_JSON", None
    )

    GOOGLE_APPLICATION_CREDENTIALS: Optional[str] = os.getenv(
        "GOOGLE_APPLICATION_CREDENTIALS", None
    )

    # Upload Directory - Vercel Compatible
    UPLOADS_DIR: Path = (
        Path("/tmp/hunar_uploads")
        if IS_VERCEL
        else BASE_DIR / "uploads"
    )


settings = Settings()

# Create uploads directory in a writable location
settings.UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
