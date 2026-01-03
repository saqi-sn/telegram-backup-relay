"""
Main FastAPI application
"""
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, File, UploadFile, Form, Depends, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from app.config import HOST, PORT
from app.models import (
    RegisterRequest, RegisterResponse, QueueStatusResponse,
    InitUploadRequest, InitUploadResponse, ChunkUploadResponse,
    CompleteUploadRequest, CompleteUploadResponse, SiteInfo
)
from app.auth import verify_api_key, register_site
from app.queue_manager import queue_manager
from app.upload_handler import upload_handler
from app.telegram_uploader import telegram_uploader
from app.logger import get_logger

logger = get_logger(__name__)

# Background task for processing queue
upload_task = None


async def process_upload_queue():
    """Background task to process upload queue"""
    logger.info("Upload queue processor started")

    while True:
        try:
            # Log queue check
            logger.debug("Checking queue for ready uploads...")

            # Get next ready session
            session = await queue_manager.get_next_ready_session()

            if session:
                logger.info(f"Processing upload {session.upload_id} for {session.site_domain}")

                try:
                    # Get assembled file
                    file_path = await upload_handler.get_assembled_file(session.upload_id)

                    if not file_path:
                        raise Exception("Assembled file not found")

                    logger.info(f"Found assembled file: {file_path}")
                    logger.info(f"Starting Telegram upload for {session.site_domain}...")

                    # Upload to Telegram
                    file_ids = await telegram_uploader.upload_file_to_telegram(
                        session.site_domain,
                        file_path
                    )

                    logger.info(f"Telegram upload completed! File IDs: {file_ids}")

                    # Mark as completed
                    await queue_manager.complete_upload(session.upload_id, file_ids)

                    # Delete upload files
                    await upload_handler.delete_upload_files(session.upload_id)

                    # Delete queue file
                    await queue_manager.delete_session(session.upload_id)

                    logger.info(f"Successfully processed upload {session.upload_id}")

                except Exception as e:
                    logger.error(f"Failed to process upload {session.upload_id}: {e}", exc_info=True)
                    await queue_manager.fail_upload(session.upload_id, str(e))

            else:
                # No uploads ready, wait before checking again
                logger.debug("No uploads ready, waiting...")
                await asyncio.sleep(10)

        except Exception as e:
            logger.error(f"Error in upload queue processor: {e}", exc_info=True)
            await asyncio.sleep(10)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown"""
    # Startup
    global upload_task
    upload_task = asyncio.create_task(process_upload_queue())
    logger.info("Application started")

    yield

    # Shutdown
    if upload_task:
        upload_task.cancel()
        try:
            await upload_task
        except asyncio.CancelledError:
            pass
    logger.info("Application shutdown")


# Create FastAPI app
app = FastAPI(
    title="WordPress Telegram Backup Relay Server",
    description="Relay server for WordPress backup to Telegram",
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "message": "Relay server is running"}


@app.post("/api/register", response_model=RegisterResponse)
async def register(request: RegisterRequest):
    """Register a WordPress site and get API key"""
    logger.info(f"Registration request from {request.site_domain}")

    # Register bot token
    token_valid = await telegram_uploader.register_bot_token(
        request.site_domain,
        request.bot_token
    )

    if not token_valid:
        raise HTTPException(
            status_code=400,
            detail="Invalid bot token or bot verification failed"
        )

    # Register site and get API key
    site_info = SiteInfo(
        site_domain=request.site_domain,
        site_url=request.site_url,
        api_key=""  # Will be generated
    )

    api_key = register_site(site_info)

    return RegisterResponse(
        success=True,
        api_key=api_key,
        message="Successfully registered with relay server"
    )


@app.get("/api/queue/status", response_model=QueueStatusResponse)
async def queue_status(site_domain: str = Depends(verify_api_key)):
    """Check if relay server is ready to accept uploads"""
    is_busy = await queue_manager.is_busy()

    if is_busy:
        return QueueStatusResponse(
            ready=False,
            queue_position=1,
            current_upload=queue_manager.current_upload_id
        )

    return QueueStatusResponse(
        ready=True,
        queue_position=0
    )


@app.post("/api/upload/init", response_model=InitUploadResponse)
async def init_upload(
    request: InitUploadRequest,
    site_domain: str = Depends(verify_api_key)
):
    """Initialize upload session"""
    logger.info(
        f"Upload init from {site_domain}: {request.filename} "
        f"({request.total_size} bytes, {request.total_chunks} chunks)"
    )

    upload_id = await upload_handler.init_upload(
        site_domain=site_domain,
        filename=request.filename,
        total_size=request.total_size,
        total_chunks=request.total_chunks
    )

    return InitUploadResponse(
        upload_id=upload_id,
        chunk_size=10485760,  # 10MB
        message="Upload session initialized"
    )


@app.post("/api/upload/chunk", response_model=ChunkUploadResponse)
async def upload_chunk(
    upload_id: str = Form(...),
    chunk_number: int = Form(...),
    chunk: UploadFile = File(...),
    site_domain: str = Depends(verify_api_key)
):
    """Upload a chunk"""
    chunks_received, total_chunks = await upload_handler.receive_chunk(
        upload_id=upload_id,
        chunk_number=chunk_number,
        chunk_file=chunk
    )

    return ChunkUploadResponse(
        success=True,
        chunk_number=chunk_number,
        chunks_received=chunks_received,
        total_chunks=total_chunks
    )


@app.post("/api/upload/complete", response_model=CompleteUploadResponse)
async def complete_upload(
    request: CompleteUploadRequest,
    background_tasks: BackgroundTasks,
    site_domain: str = Depends(verify_api_key)
):
    """Complete upload and add to queue"""
    logger.info(f"Upload complete request for {request.upload_id}")

    # Assemble file in background
    background_tasks.add_task(assemble_and_queue, request.upload_id)

    return CompleteUploadResponse(
        success=True,
        message="Upload completed and queued for Telegram upload",
        queued=True
    )


async def assemble_and_queue(upload_id: str):
    """Assemble file and add to queue"""
    try:
        # Assemble chunks
        await upload_handler.assemble_file(upload_id)

        # Get session and add to queue
        session = await queue_manager.get_session(upload_id)

        if session:
            await queue_manager.add_to_queue(session)
            logger.info(f"Upload {upload_id} added to queue")

    except Exception as e:
        logger.error(f"Failed to assemble and queue {upload_id}: {e}")
        await queue_manager.fail_upload(upload_id, str(e))


@app.get("/api/logs")
async def get_logs(
    lines: int = 100,
    site_domain: str = Depends(verify_api_key)
):
    """Get recent logs (admin only)"""
    if site_domain != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")

    # Return simple message for now
    return {"message": "Check Docker logs with: docker logs <container-name>"}


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    """Global exception handler"""
    logger.error(f"Unhandled exception: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"}
    )


if __name__ == "__main__":
    import uvicorn

    logger.info(f"Starting relay server on {HOST}:{PORT}")

    uvicorn.run(
        "main:app",
        host=HOST,
        port=PORT,
        log_level="info",
        reload=False
    )
