"""
File-based queue manager
"""
import json
import asyncio
from pathlib import Path
from typing import Optional, List
from datetime import datetime
from app.config import QUEUE_DIR
from app.models import UploadSession, UploadStatus
from app.logger import get_logger

logger = get_logger(__name__)


class QueueManager:
    """Manage upload queue using file system"""

    def __init__(self):
        self.queue_dir = QUEUE_DIR
        self.current_upload_id: Optional[str] = None
        self.lock = asyncio.Lock()

    def _get_queue_file(self, upload_id: str) -> Path:
        """Get queue file path for upload ID"""
        return self.queue_dir / f"{upload_id}.json"

    async def add_to_queue(self, session: UploadSession) -> bool:
        """Add upload session to queue"""
        async with self.lock:
            queue_file = self._get_queue_file(session.upload_id)

            # Update session status
            session.status = UploadStatus.READY
            session.updated_at = datetime.utcnow()

            # Save to file
            with open(queue_file, 'w') as f:
                json.dump(session.dict(), f, indent=2, default=str)

            logger.info(f"Added upload {session.upload_id} to queue for {session.site_domain}")
            return True

    async def get_session(self, upload_id: str) -> Optional[UploadSession]:
        """Get upload session by ID"""
        queue_file = self._get_queue_file(upload_id)

        if not queue_file.exists():
            return None

        try:
            with open(queue_file, 'r') as f:
                data = json.load(f)
                return UploadSession(**data)
        except (json.JSONDecodeError, Exception) as e:
            logger.error(f"Failed to load session {upload_id}: {e}")
            return None

    async def update_session(self, session: UploadSession):
        """Update upload session"""
        async with self.lock:
            session.updated_at = datetime.utcnow()
            queue_file = self._get_queue_file(session.upload_id)

            with open(queue_file, 'w') as f:
                json.dump(session.dict(), f, indent=2, default=str)

    async def get_next_ready_session(self) -> Optional[UploadSession]:
        """Get next session ready for upload"""
        async with self.lock:
            # If already uploading, return None
            if self.current_upload_id:
                logger.debug(f"Already uploading: {self.current_upload_id}")
                return None

            # Find ready sessions
            ready_sessions = []
            all_sessions = []

            for queue_file in self.queue_dir.glob("*.json"):
                try:
                    with open(queue_file, 'r') as f:
                        data = json.load(f)
                        session = UploadSession(**data)
                        all_sessions.append(f"{session.upload_id[:8]}: {session.status}")

                        if session.status == UploadStatus.READY:
                            ready_sessions.append(session)
                            logger.info(f"Found ready session: {session.upload_id}")
                except Exception as e:
                    logger.error(f"Failed to read queue file {queue_file}: {e}")

            logger.debug(f"Queue check - Total sessions: {len(all_sessions)}, Ready: {len(ready_sessions)}")
            if all_sessions:
                logger.debug(f"All sessions: {all_sessions}")

            if not ready_sessions:
                return None

            # Sort by created_at (oldest first)
            ready_sessions.sort(key=lambda s: s.created_at)

            # Return oldest session
            next_session = ready_sessions[0]
            next_session.status = UploadStatus.UPLOADING
            self.current_upload_id = next_session.upload_id

            await self.update_session(next_session)

            logger.info(f"Next session for upload: {next_session.upload_id}")
            return next_session

    async def complete_upload(self, upload_id: str, telegram_file_ids: List[str]):
        """Mark upload as completed"""
        async with self.lock:
            session = await self.get_session(upload_id)

            if not session:
                logger.error(f"Session not found: {upload_id}")
                return

            session.status = UploadStatus.COMPLETED
            session.telegram_file_ids = telegram_file_ids

            await self.update_session(session)

            # Clear current upload if this was it
            if self.current_upload_id == upload_id:
                self.current_upload_id = None

            logger.info(f"Upload completed: {upload_id}")

    async def fail_upload(self, upload_id: str, error_message: str):
        """Mark upload as failed"""
        async with self.lock:
            session = await self.get_session(upload_id)

            if not session:
                logger.error(f"Session not found: {upload_id}")
                return

            session.status = UploadStatus.FAILED
            session.error_message = error_message

            await self.update_session(session)

            # Clear current upload if this was it
            if self.current_upload_id == upload_id:
                self.current_upload_id = None

            logger.error(f"Upload failed: {upload_id} - {error_message}")

    async def delete_session(self, upload_id: str):
        """Delete upload session from queue"""
        async with self.lock:
            queue_file = self._get_queue_file(upload_id)

            if queue_file.exists():
                queue_file.unlink()
                logger.info(f"Deleted session: {upload_id}")

            # Clear current upload if this was it
            if self.current_upload_id == upload_id:
                self.current_upload_id = None

    async def is_busy(self) -> bool:
        """Check if currently uploading to Telegram"""
        return self.current_upload_id is not None

    async def get_queue_position(self, upload_id: str) -> int:
        """Get position in queue (0 = next to upload)"""
        async with self.lock:
            ready_sessions = []

            for queue_file in self.queue_dir.glob("*.json"):
                try:
                    with open(queue_file, 'r') as f:
                        data = json.load(f)
                        session = UploadSession(**data)

                        if session.status == UploadStatus.READY:
                            ready_sessions.append(session)
                except Exception:
                    pass

            # Sort by created_at
            ready_sessions.sort(key=lambda s: s.created_at)

            # Find position
            for i, session in enumerate(ready_sessions):
                if session.upload_id == upload_id:
                    return i

            return -1

    async def get_all_sessions(self) -> List[UploadSession]:
        """Get all sessions"""
        sessions = []

        for queue_file in self.queue_dir.glob("*.json"):
            try:
                with open(queue_file, 'r') as f:
                    data = json.load(f)
                    sessions.append(UploadSession(**data))
            except Exception as e:
                logger.error(f"Failed to read queue file {queue_file}: {e}")

        return sessions


# Global queue manager instance
queue_manager = QueueManager()
