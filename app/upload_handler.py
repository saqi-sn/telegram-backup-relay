"""
Upload handler for receiving chunks from WordPress plugin
"""
import uuid
import aiofiles
from pathlib import Path
from fastapi import UploadFile, HTTPException
from typing import Optional
from app.config import UPLOADS_DIR, CHUNK_SIZE
from app.models import UploadSession, UploadStatus
from app.queue_manager import queue_manager
from app.logger import get_logger

logger = get_logger(__name__)


class UploadHandler:
    """Handle file uploads from WordPress sites"""

    def __init__(self):
        self.uploads_dir = UPLOADS_DIR

    def _get_upload_dir(self, upload_id: str) -> Path:
        """Get upload directory for session"""
        upload_dir = self.uploads_dir / upload_id
        upload_dir.mkdir(parents=True, exist_ok=True)
        return upload_dir

    def _get_chunk_path(self, upload_id: str, chunk_number: int) -> Path:
        """Get path for chunk file"""
        upload_dir = self._get_upload_dir(upload_id)
        return upload_dir / f"chunk_{chunk_number:04d}"

    def _get_assembled_path(self, upload_id: str, filename: str) -> Path:
        """Get path for assembled file"""
        upload_dir = self._get_upload_dir(upload_id)
        return upload_dir / filename

    async def init_upload(
        self,
        site_domain: str,
        filename: str,
        total_size: int,
        total_chunks: int
    ) -> str:
        """Initialize upload session"""
        upload_id = str(uuid.uuid4())

        session = UploadSession(
            upload_id=upload_id,
            site_domain=site_domain,
            filename=filename,
            total_size=total_size,
            total_chunks=total_chunks,
            chunks_received=0,
            status=UploadStatus.RECEIVING
        )

        # Save session to queue
        await queue_manager.update_session(session)

        logger.info(
            f"Initialized upload {upload_id} for {site_domain}: "
            f"{filename} ({total_size} bytes, {total_chunks} chunks)"
        )

        return upload_id

    async def receive_chunk(
        self,
        upload_id: str,
        chunk_number: int,
        chunk_file: UploadFile
    ) -> tuple[int, int]:
        """Receive and save chunk"""
        session = await queue_manager.get_session(upload_id)

        if not session:
            raise HTTPException(status_code=404, detail="Upload session not found")

        if session.status != UploadStatus.RECEIVING:
            raise HTTPException(
                status_code=400,
                detail=f"Upload session is not in receiving state: {session.status}"
            )

        # Save chunk to disk
        chunk_path = self._get_chunk_path(upload_id, chunk_number)

        async with aiofiles.open(chunk_path, 'wb') as f:
            content = await chunk_file.read()
            await f.write(content)

        # Update session
        session.chunks_received += 1
        await queue_manager.update_session(session)

        logger.info(
            f"Received chunk {chunk_number} for {upload_id} "
            f"({session.chunks_received}/{session.total_chunks})"
        )

        return session.chunks_received, session.total_chunks

    async def assemble_file(self, upload_id: str) -> Path:
        """Assemble chunks into complete file"""
        session = await queue_manager.get_session(upload_id)

        if not session:
            raise HTTPException(status_code=404, detail="Upload session not found")

        if session.chunks_received != session.total_chunks:
            raise HTTPException(
                status_code=400,
                detail=f"Not all chunks received: {session.chunks_received}/{session.total_chunks}"
            )

        assembled_path = self._get_assembled_path(upload_id, session.filename)

        logger.info(f"Assembling {session.total_chunks} chunks for {upload_id}")

        # Assemble chunks
        async with aiofiles.open(assembled_path, 'wb') as outfile:
            for i in range(session.total_chunks):
                chunk_path = self._get_chunk_path(upload_id, i)

                if not chunk_path.exists():
                    raise HTTPException(
                        status_code=500,
                        detail=f"Chunk {i} is missing"
                    )

                async with aiofiles.open(chunk_path, 'rb') as infile:
                    content = await infile.read()
                    await outfile.write(content)

        # Delete chunks to save space
        await self._delete_chunks(upload_id, session.total_chunks)

        logger.info(f"Assembled file for {upload_id}: {assembled_path}")

        return assembled_path

    async def _delete_chunks(self, upload_id: str, total_chunks: int):
        """Delete chunk files"""
        for i in range(total_chunks):
            chunk_path = self._get_chunk_path(upload_id, i)
            if chunk_path.exists():
                chunk_path.unlink()

        logger.info(f"Deleted {total_chunks} chunks for {upload_id}")

    async def delete_upload_files(self, upload_id: str):
        """Delete all files for upload session"""
        upload_dir = self._get_upload_dir(upload_id)

        if upload_dir.exists():
            # Delete all files in directory
            for file_path in upload_dir.glob("*"):
                if file_path.is_file():
                    file_path.unlink()

            # Delete directory
            upload_dir.rmdir()

            logger.info(f"Deleted all files for upload {upload_id}")

    async def get_assembled_file(self, upload_id: str) -> Optional[Path]:
        """Get path to assembled file if it exists"""
        session = await queue_manager.get_session(upload_id)

        if not session:
            return None

        assembled_path = self._get_assembled_path(upload_id, session.filename)

        if assembled_path.exists():
            return assembled_path

        return None


# Global upload handler instance
upload_handler = UploadHandler()
