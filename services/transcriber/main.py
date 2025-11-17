"""
Transcriber Service - FastAPI application for audio transcription using local Whisper model.
"""
import sys
import os
from contextlib import asynccontextmanager

# Add shared path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
import httpx
from datetime import datetime

from config import settings
from whisper_service import WhisperTranscriber
from shared.models.schemas import AudioChunkData, TranscriptionData
from shared.utils.logging_config import setup_logging, get_logger
from shared.utils.metrics import get_metrics

# Setup logging
setup_logging(settings.service_name, settings.log_level)
logger = get_logger(__name__)
metrics = get_metrics()

# Global transcriber instance
transcriber: WhisperTranscriber = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle."""
    global transcriber

    # Startup
    logger.info(f"Starting {settings.service_name} service")
    logger.info(f"Whisper model: {settings.whisper_model}, device: {settings.whisper_device}")

    transcriber = WhisperTranscriber(
        model_name=settings.whisper_model,
        device=settings.whisper_device,
        language=settings.whisper_language
    )

    try:
        await transcriber.load_model()
        logger.info("Transcriber service ready")
    except Exception as e:
        logger.error(f"Failed to load Whisper model: {e}")
        raise

    yield

    # Shutdown
    logger.info(f"Shutting down {settings.service_name} service")


app = FastAPI(
    title="Transcriber Service",
    description="Audio transcription service using local Whisper model",
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/health")
async def health_check():
    model_loaded = transcriber is not None and transcriber.model is not None
    return {
        "status": "healthy" if model_loaded else "loading",
        "service": settings.service_name
    }


@app.get("/metrics")
async def get_metrics_endpoint():
    return metrics.get_stats()




@app.post("/transcribe")
async def transcribe_audio(
    meeting_id: str = Form(...),
    speaker_id: str = Form(...),
    speaker_name: str = Form(None),
    timestamp_ms: int = Form(...),
    duration_ms: int = Form(...),
    sample_rate: int = Form(16000),
    audio_file: UploadFile = File(...)
):
    """
    Transcribe audio chunk from attendee bot.

    This endpoint receives diarized audio chunks and returns transcriptions.
    Optionally forwards the transcription to the processing service.

    Args:
        meeting_id: Unique meeting identifier
        speaker_id: Speaker UUID from diarization
        speaker_name: Optional speaker name
        timestamp_ms: Audio timestamp in milliseconds
        duration_ms: Audio duration in milliseconds
        sample_rate: Audio sample rate (default 16000 Hz)
        audio_file: Audio file (raw PCM data)

    Returns:
        Transcription result
    """
    try:
        logger.info(
            f"Received transcription request: meeting={meeting_id}, "
            f"speaker={speaker_id}, duration={duration_ms}ms"
        )

        audio_data = await audio_file.read()

        if not audio_data:
            raise HTTPException(status_code=400, detail="Empty audio data")

        result = await transcriber.transcribe(
            audio_data=audio_data,
            sample_rate=sample_rate,
            speaker_id=speaker_id
        )

        transcription = TranscriptionData(
            meeting_id=meeting_id,
            speaker_id=speaker_id,
            speaker_name=speaker_name,
            text=result["text"],
            timestamp_ms=timestamp_ms,
            duration_ms=duration_ms,
            language=result.get("language"),
            confidence=None
        )

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    f"{settings.processing_service_url}/transcriptions",
                    json=transcription.model_dump()
                )
                response.raise_for_status()
                logger.info(f"Forwarded transcription to processing service: {meeting_id}")
        except Exception as e:
            logger.error(f"Failed to forward transcription to processing service: {e}")

        return JSONResponse(
            status_code=200,
            content={
                "status": "success",
                "transcription": transcription.model_dump(),
                "whisper_segments": result.get("segments", [])
            }
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Transcription error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")


@app.post("/transcribe-batch")
async def transcribe_batch(audio_chunks: list[AudioChunkData]):
    """
    Batch transcribe multiple audio chunks.

    Args:
        audio_chunks: List of audio chunks to transcribe

    Returns:
        List of transcription results
    """
    try:
        logger.info(f"Received batch transcription request: {len(audio_chunks)} chunks")

        results = []
        for chunk in audio_chunks:
            try:
                result = await transcriber.transcribe(
                    audio_data=chunk.audio_data,
                    sample_rate=chunk.sample_rate,
                    speaker_id=chunk.speaker_id
                )

                transcription = TranscriptionData(
                    meeting_id=chunk.meeting_id,
                    speaker_id=chunk.speaker_id,
                    speaker_name=chunk.speaker_name,
                    text=result["text"],
                    timestamp_ms=chunk.timestamp_ms,
                    duration_ms=chunk.duration_ms,
                    language=result.get("language")
                )

                results.append(transcription)

            except Exception as e:
                logger.error(f"Failed to transcribe chunk: {e}")

        return JSONResponse(
            status_code=200,
            content={"status": "success", "transcriptions": [r.model_dump() for r in results]}
        )

    except Exception as e:
        logger.error(f"Batch transcription error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Batch transcription failed: {str(e)}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        reload=False
    )
