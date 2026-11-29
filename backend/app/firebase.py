import json
import logging
import os
from pathlib import Path
from typing import Optional, Dict, Any
from fastapi import Header, HTTPException, Depends
import firebase_admin
from firebase_admin import credentials, firestore, auth
from app.config import settings

logger = logging.getLogger("hunar_firebase")

_firebase_app: Optional[firebase_admin.App] = None
_firestore_client: Optional[firestore.Client] = None

def get_firebase_app() -> firebase_admin.App:
    global _firebase_app
    if _firebase_app is not None:
        return _firebase_app

    if len(firebase_admin._apps) > 0:
        _firebase_app = firebase_admin.get_app()
        return _firebase_app

    cred = None
    service_account_raw = settings.FIREBASE_SERVICE_ACCOUNT_JSON
    google_creds_path = settings.GOOGLE_APPLICATION_CREDENTIALS

    if service_account_raw:
        try:
            # Check if it's a JSON string
            trimmed = service_account_raw.strip()
            if trimmed.startswith("{"):
                cred_dict = json.loads(trimmed)
                cred = credentials.Certificate(cred_dict)
            else:
                raw_path = Path(trimmed)
                if not raw_path.is_absolute():
                    candidate = settings.BASE_DIR / raw_path
                    if candidate.exists():
                        raw_path = candidate
                if raw_path.exists():
                    cred = credentials.Certificate(str(raw_path))
        except Exception as e:
            logger.warning(f"Failed to load FIREBASE_SERVICE_ACCOUNT_JSON: {e}")

    if not cred and google_creds_path:
        try:
            p = Path(google_creds_path.strip())
            if not p.is_absolute():
                candidate = settings.BASE_DIR / p
                if candidate.exists():
                    p = candidate
            if p.exists():
                cred = credentials.Certificate(str(p))
        except Exception as e:
            logger.warning(f"Failed to load GOOGLE_APPLICATION_CREDENTIALS: {e}")

    options = {"projectId": settings.FIREBASE_PROJECT_ID}
    try:
        if cred:
            _firebase_app = firebase_admin.initialize_app(cred, options=options)
        else:
            # Default / Project ID initialization
            _firebase_app = firebase_admin.initialize_app(options=options)
        logger.info(f"Firebase app initialized successfully for project: {settings.FIREBASE_PROJECT_ID}")
    except Exception as e:
        logger.warning(f"Firebase initialize_app fallback: {e}")
        try:
            _firebase_app = firebase_admin.get_app()
        except Exception:
            # Local development fallback without live cloud credentials
            _firebase_app = firebase_admin.initialize_app(options=options)

    return _firebase_app

def has_valid_credentials() -> bool:
    if settings.FIREBASE_SERVICE_ACCOUNT_JSON and settings.FIREBASE_SERVICE_ACCOUNT_JSON.strip():
        return True
    if settings.GOOGLE_APPLICATION_CREDENTIALS:
        p = Path(settings.GOOGLE_APPLICATION_CREDENTIALS.strip())
        if p.exists() or (settings.BASE_DIR / p).exists():
            return True
    if os.environ.get("FIRESTORE_EMULATOR_HOST"):
        return True
    return False

def get_firestore_client():
    global _firestore_client
    if _firestore_client is not None:
        return _firestore_client

    if not has_valid_credentials():
        logger.info("No service account credentials provided; using resilient in-memory local fallback.")
        return None

    app = get_firebase_app()
    try:
        _firestore_client = firestore.client(app=app)
    except Exception as e:
        logger.error(f"Error creating Firestore client: {e}")
        return None
    return _firestore_client

def verify_firebase_token(id_token: str) -> Optional[Dict[str, Any]]:
    """Verifies Firebase ID token and returns decoded claims."""
    try:
        get_firebase_app()
        decoded = auth.verify_id_token(id_token)
        return decoded
    except Exception as e:
        logger.warning(f"Token verification failed: {e}")
        return None

async def get_current_user_and_business(
    authorization: Optional[str] = Header(None)
) -> Dict[str, str]:
    """
    FastAPI dependency to authenticate requests and isolate business data.
    Returns: {"user_id": ..., "business_id": ..., "email": ...}
    """
    if authorization and authorization.startswith("Bearer "):
        token = authorization.split("Bearer ")[1].strip()
        decoded = verify_firebase_token(token)
        if decoded:
            uid = decoded.get("uid", "anonymous")
            email = decoded.get("email", "")
            # Every authenticated user maps to an isolated business
            business_id = f"biz_{uid}"
            return {
                "user_id": uid,
                "business_id": business_id,
                "email": email
            }
        else:
            # Invalid token
            raise HTTPException(status_code=401, detail="Invalid or expired authentication token")

    # In production, require authentication for protected endpoints
    if settings.APP_ENV == "production":
        raise HTTPException(
            status_code=401,
            detail="Authorization header with Bearer token required in production"
        )

    # Fallback for local development / testing only
    return {
        "user_id": "default_user",
        "business_id": "default_business",
        "email": "owner@hunarai.com"
    }

def get_current_business_id(
    user_info: Dict[str, str] = Depends(get_current_user_and_business)
) -> str:
    return user_info["business_id"]
