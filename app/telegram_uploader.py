"""
Telegram uploader for sending files to Telegram
"""
import json
import asyncio
from pathlib import Path
from typing import List, Optional
from cryptography.fernet import Fernet
from telegram import Bot
from telegram.error import TelegramError, InvalidToken
from app.config import BOT_TOKENS_FILE, TELEGRAM_SPLIT_SIZE, ENCRYPTION_KEY
from app.models import BotTokenInfo
from app.logger import get_logger

logger = get_logger(__name__)


class TelegramUploader:
    """Handle uploads to Telegram"""

    def __init__(self):
        self.cipher = Fernet(ENCRYPTION_KEY.encode())
        self.bots = {}  # Cache of Bot instances

    def _load_bot_tokens(self) -> dict:
        """Load bot tokens from file"""
        if not BOT_TOKENS_FILE.exists():
            return {}

        try:
            with open(BOT_TOKENS_FILE, 'r') as f:
                return json.load(f)
        except json.JSONDecodeError:
            logger.error("Failed to decode bot tokens file")
            return {}

    def _save_bot_tokens(self, tokens: dict):
        """Save bot tokens to file"""
        with open(BOT_TOKENS_FILE, 'w') as f:
            json.dump(tokens, f, indent=2, default=str)

    def _encrypt_token(self, token: str) -> str:
        """Encrypt bot token"""
        return self.cipher.encrypt(token.encode()).decode()

    def _decrypt_token(self, encrypted_token: str) -> str:
        """Decrypt bot token"""
        return self.cipher.decrypt(encrypted_token.encode()).decode()

    async def register_bot_token(self, site_domain: str, bot_token: str) -> bool:
        """Register and encrypt bot token for site"""
        tokens = self._load_bot_tokens()

        encrypted_token = self._encrypt_token(bot_token)

        tokens[site_domain] = {
            'encrypted_token': encrypted_token,
            'last_verified': None,
            'is_valid': True
        }

        self._save_bot_tokens(tokens)
        logger.info(f"Registered bot token for {site_domain}")

        # Verify token
        is_valid = await self._verify_bot_token(site_domain, bot_token)

        if is_valid:
            logger.info(f"Bot token verified for {site_domain}")
        else:
            logger.error(f"Bot token verification failed for {site_domain}")

        return is_valid

    async def get_bot_token(self, site_domain: str) -> Optional[str]:
        """Get decrypted bot token for site"""
        tokens = self._load_bot_tokens()

        if site_domain not in tokens:
            logger.error(f"No bot token found for {site_domain}")
            return None

        encrypted_token = tokens[site_domain]['encrypted_token']

        try:
            return self._decrypt_token(encrypted_token)
        except Exception as e:
            logger.error(f"Failed to decrypt token for {site_domain}: {e}")
            return None

    async def _verify_bot_token(self, site_domain: str, bot_token: str) -> bool:
        """Verify bot token is valid"""
        try:
            bot = Bot(token=bot_token)
            me = await bot.get_me()
            logger.info(f"Bot verified: @{me.username}")
            return True
        except InvalidToken:
            logger.error(f"Invalid bot token for {site_domain}")
            return False
        except Exception as e:
            logger.error(f"Bot verification error for {site_domain}: {e}")
            return False

    async def get_bot(self, site_domain: str) -> Optional[Bot]:
        """Get Bot instance for site"""
        # Check cache
        if site_domain in self.bots:
            return self.bots[site_domain]

        # Get token
        bot_token = await self.get_bot_token(site_domain)

        if not bot_token:
            return None

        # Create bot instance
        bot = Bot(token=bot_token)

        # Cache it
        self.bots[site_domain] = bot

        return bot

    async def split_file(self, file_path: Path) -> List[Path]:
        """Split file into chunks for Telegram (1.5GB each)"""
        file_size = file_path.stat().st_size

        # If file is smaller than split size, return as-is
        if file_size <= TELEGRAM_SPLIT_SIZE:
            return [file_path]

        logger.info(f"Splitting {file_path.name} ({file_size} bytes) into 1.5GB parts")

        parts = []
        part_number = 0
        bytes_read = 0

        with open(file_path, 'rb') as infile:
            while bytes_read < file_size:
                part_path = file_path.parent / f"{file_path.stem}_part{part_number:03d}{file_path.suffix}"

                with open(part_path, 'wb') as outfile:
                    remaining = min(TELEGRAM_SPLIT_SIZE, file_size - bytes_read)
                    outfile.write(infile.read(remaining))

                parts.append(part_path)
                bytes_read += remaining
                part_number += 1

        logger.info(f"Split file into {len(parts)} parts")

        return parts

    async def upload_file_to_telegram(
        self,
        site_domain: str,
        file_path: Path,
        chat_id: Optional[str] = None
    ) -> List[str]:
        """Upload file to Telegram and return file IDs"""
        bot = await self.get_bot(site_domain)

        if not bot:
            raise Exception(f"No bot available for {site_domain}")

        # Get bot's own chat (saved messages)
        if not chat_id:
            me = await bot.get_me()
            chat_id = me.id

        # Split file if needed
        parts = await self.split_file(file_path)

        file_ids = []

        for i, part_path in enumerate(parts):
            logger.info(f"Uploading part {i+1}/{len(parts)}: {part_path.name}")

            try:
                # Upload as document
                with open(part_path, 'rb') as f:
                    message = await bot.send_document(
                        chat_id=chat_id,
                        document=f,
                        filename=part_path.name,
                        caption=f"Backup: {part_path.name}"
                    )

                file_ids.append(message.document.file_id)
                logger.info(f"Uploaded part {i+1}/{len(parts)}: {message.document.file_id}")

                # Delete part if it was created by splitting
                if part_path != file_path:
                    part_path.unlink()

            except TelegramError as e:
                logger.error(f"Failed to upload part {i+1}: {e}")

                # Clean up remaining parts
                for remaining_part in parts[i:]:
                    if remaining_part != file_path and remaining_part.exists():
                        remaining_part.unlink()

                raise Exception(f"Telegram upload failed: {e}")

        logger.info(f"Successfully uploaded {len(parts)} parts to Telegram")

        return file_ids

    async def invalidate_token(self, site_domain: str):
        """Mark bot token as invalid"""
        tokens = self._load_bot_tokens()

        if site_domain in tokens:
            tokens[site_domain]['is_valid'] = False
            self._save_bot_tokens(tokens)

            # Remove from cache
            if site_domain in self.bots:
                del self.bots[site_domain]

            logger.warning(f"Invalidated bot token for {site_domain}")


# Global telegram uploader instance
telegram_uploader = TelegramUploader()
