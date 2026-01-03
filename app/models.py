"""
Pydantic models for request/response validation
"""
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from enum import Enum


class UploadStatus(str, Enum):
    RECEIVING = "receiving"
    READY = "ready"
    UPLOADING = "uploading"
    COMPLETED = "completed"
    FAILED = "failed"


class RegisterRequest(BaseModel):
    site_domain: str
    site_url: str
    bot_token: str


class RegisterResponse(BaseModel):
    success: bool
    api_key: str
    message: str


class QueueStatusResponse(BaseModel):
    ready: bool
    queue_position: int = 0
    current_upload: Optional[str] = None


class InitUploadRequest(BaseModel):
    filename: str
    total_size: int
    total_chunks: int
    site_domain: str


class InitUploadResponse(BaseModel):
    upload_id: str
    chunk_size: int
    message: str


class ChunkUploadResponse(BaseModel):
    success: bool
    chunk_number: int
    chunks_received: int
    total_chunks: int


class CompleteUploadRequest(BaseModel):
    upload_id: str


class CompleteUploadResponse(BaseModel):
    success: bool
    message: str
    queued: bool


class UploadSession(BaseModel):
    upload_id: str
    site_domain: str
    filename: str
    total_size: int
    total_chunks: int
    chunks_received: int = 0
    status: UploadStatus = UploadStatus.RECEIVING
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    telegram_file_ids: List[str] = []
    error_message: Optional[str] = None

    class Config:
        use_enum_values = True


class SiteInfo(BaseModel):
    site_domain: str
    site_url: str
    api_key: str
    created_at: datetime = Field(default_factory=datetime.utcnow)


class BotTokenInfo(BaseModel):
    site_domain: str
    encrypted_token: str
    last_verified: Optional[datetime] = None
    is_valid: bool = True
