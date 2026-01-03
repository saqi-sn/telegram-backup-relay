"""
Authentication and authorization module
"""
import json
import secrets
from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader
from pathlib import Path
from typing import Optional
from app.config import API_KEYS_FILE, ADMIN_API_KEY
from app.models import SiteInfo
from app.logger import get_logger

logger = get_logger(__name__)

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def generate_api_key() -> str:
    """Generate a secure random API key"""
    return secrets.token_urlsafe(32)


def load_api_keys() -> dict:
    """Load API keys from file"""
    if not API_KEYS_FILE.exists():
        return {}

    try:
        with open(API_KEYS_FILE, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError:
        logger.error("Failed to decode API keys file")
        return {}


def save_api_keys(api_keys: dict):
    """Save API keys to file"""
    with open(API_KEYS_FILE, 'w') as f:
        json.dump(api_keys, f, indent=2, default=str)


def register_site(site_info: SiteInfo) -> str:
    """Register a new site and generate API key"""
    api_keys = load_api_keys()

    # Check if site already registered
    for key, data in api_keys.items():
        if data.get('site_domain') == site_info.site_domain:
            logger.info(f"Site {site_info.site_domain} already registered")
            return key

    # Generate new API key
    api_key = generate_api_key()

    api_keys[api_key] = {
        'site_domain': site_info.site_domain,
        'site_url': site_info.site_url,
        'created_at': site_info.created_at.isoformat()
    }

    save_api_keys(api_keys)
    logger.info(f"Registered new site: {site_info.site_domain} with API key")

    return api_key


def verify_api_key(api_key: str = Security(api_key_header)) -> str:
    """Verify API key and return site domain"""
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key is missing"
        )

    # Check if it's admin key
    if api_key == ADMIN_API_KEY:
        return "admin"

    api_keys = load_api_keys()

    if api_key not in api_keys:
        logger.warning(f"Invalid API key attempted: {api_key[:10]}...")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key"
        )

    site_domain = api_keys[api_key]['site_domain']
    logger.debug(f"API key verified for site: {site_domain}")

    return site_domain


def get_site_info(api_key: str) -> Optional[dict]:
    """Get site information by API key"""
    api_keys = load_api_keys()
    return api_keys.get(api_key)


def get_api_key_for_domain(site_domain: str) -> Optional[str]:
    """Get API key for a site domain"""
    api_keys = load_api_keys()

    for key, data in api_keys.items():
        if data.get('site_domain') == site_domain:
            return key

    return None
