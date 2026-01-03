"""
Configuration module for relay server
"""
import os
from pathlib import Path

# Base directory
BASE_DIR = Path(__file__).parent.parent

# Data directories
DATA_DIR = BASE_DIR / "data"
QUEUE_DIR = DATA_DIR / "queue"
UPLOADS_DIR = DATA_DIR / "uploads"
API_KEYS_FILE = DATA_DIR / "api_keys.json"
BOT_TOKENS_FILE = DATA_DIR / "bot_tokens.json"

# Create directories if they don't exist
QUEUE_DIR.mkdir(parents=True, exist_ok=True)
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

# Server settings
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", 8000))
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "change-this-admin-key")

# Upload settings
MAX_UPLOAD_SIZE = int(os.getenv("MAX_UPLOAD_SIZE", 2147483648))  # 2GB
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", 10485760))  # 10MB
TELEGRAM_SPLIT_SIZE = int(os.getenv("TELEGRAM_SPLIT_SIZE", 1610612736))  # 1.5GB

# Telegram settings
TELEGRAM_MAX_FILE_SIZE = 2147483648  # 2GB hard limit

# Queue settings
MAX_CONCURRENT_UPLOADS = 1  # Only one site can upload to Telegram at a time

# Logging
LOG_LEVEL = os.getenv("LOG_LEVEL", "DEBUG")
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

# Encryption key for bot tokens (generate with: python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
ENCRYPTION_KEY = os.getenv("ENCRYPTION_KEY", "")

# If no encryption key is set, generate one
if not ENCRYPTION_KEY:
    from cryptography.fernet import Fernet
    ENCRYPTION_KEY = Fernet.generate_key().decode()
    print(f"Generated encryption key: {ENCRYPTION_KEY}")
    print("Please set this as ENCRYPTION_KEY environment variable!")
