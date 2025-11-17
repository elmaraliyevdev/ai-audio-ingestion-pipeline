import sys
import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import settings
from database import init_db, get_db, Meeting, Transcription, Summary
from summarizer import LLMSummarizer
from websocket_manager import ConnectionManager
from shared.models.schemas import (
    TranscriptionData,
    MeetingTranscript,
    MeetingSummary,
    SpeakerTranscript,
    MeetingStatus as MeetingStatusEnum
)
from shared.utils.logging_config import setup_logging, get_logger
from shared.utils.metrics import get_metrics

# Setup logging
setup_logging(settings.service_name, settings.log_level)
logger = get_logger(__name__)
metrics = get_metrics()

# Global instances
summarizer: Optional[LLMSummarizer] = None
ws_manager = ConnectionManager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global summarizer

    logger.info(f"Starting {settings.service_name} service")

    await init_db()
    logger.info("Database initialized")

    if settings.openai_api_key:
        try:
            summarizer = LLMSummarizer()
            logger.info("Summarizer initialized")
        except Exception as e:
            logger.error(f"Failed to initialize summarizer: {e}")
            summarizer = None
    else:
        logger.warning("No LLM API keys configured, summarization will be disabled")

    logger.info("Processing service ready")

    yield

    logger.info(f"Shutting down {settings.service_name} service")


app = FastAPI(
    title="Processing Service",
    description="Meeting transcript storage and summarization service",
    version="1.0.0",
    lifespan=lifespan
)


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": settings.service_name
    }


@app.get("/metrics")
async def get_metrics_endpoint():
    return metrics.get_stats()




@app.post("/meetings/{meeting_id}/start")
async def start_meeting(meeting_id: str, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Meeting).filter(Meeting.id == meeting_id))
        existing_meeting = result.scalar_one_or_none()

        if existing_meeting:
            logger.info(f"Meeting {meeting_id} already exists")
            return JSONResponse(
                status_code=200,
                content={"status": "existing", "meeting_id": meeting_id}
            )

        meeting = Meeting(id=meeting_id, status="active", started_at=datetime.utcnow())
        db.add(meeting)
        await db.commit()

        logger.info(f"Started new meeting: {meeting_id}")
        metrics.increment("meetings_started")

        return JSONResponse(
            status_code=201,
            content={"status": "created", "meeting_id": meeting_id}
        )

    except Exception as e:
        logger.error(f"Error starting meeting {meeting_id}: {e}", exc_info=True)
        await db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/transcriptions")
async def add_transcription(
    transcription: TranscriptionData,
    db: AsyncSession = Depends(get_db)
):
    try:
        logger.info(
            f"Received transcription: meeting={transcription.meeting_id}, "
            f"speaker={transcription.speaker_id}, text_len={len(transcription.text)}"
        )

        result = await db.execute(select(Meeting).filter(Meeting.id == transcription.meeting_id))
        meeting = result.scalar_one_or_none()

        if not meeting:
            meeting = Meeting(
                id=transcription.meeting_id,
                status="active",
                started_at=datetime.utcnow()
            )
            db.add(meeting)
            logger.info(f"Auto-created meeting: {transcription.meeting_id}")

        db_transcription = Transcription(
            meeting_id=transcription.meeting_id,
            speaker_id=transcription.speaker_id,
            speaker_name=transcription.speaker_name,
            text=transcription.text,
            timestamp_ms=transcription.timestamp_ms,
            duration_ms=transcription.duration_ms
        )
        db.add(db_transcription)
        await db.commit()

        metrics.increment("transcriptions_stored")

        await ws_manager.broadcast_to_meeting(
            transcription.meeting_id,
            {
                "type": "transcription",
                "data": transcription.model_dump()
            }
        )

        return JSONResponse(
            status_code=201,
            content={"status": "success", "message": "Transcription stored"}
        )

    except Exception as e:
        logger.error(f"Error storing transcription: {e}", exc_info=True)
        await db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/meetings/{meeting_id}/transcript")
async def get_transcript(meeting_id: str, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(
            select(Meeting)
            .options(selectinload(Meeting.transcriptions))
            .filter(Meeting.id == meeting_id)
        )
        meeting = result.scalar_one_or_none()

        if not meeting:
            raise HTTPException(status_code=404, detail="Meeting not found")

        speakers_dict = {}
        for trans in meeting.transcriptions:
            if trans.speaker_id not in speakers_dict:
                speakers_dict[trans.speaker_id] = SpeakerTranscript(
                    speaker_id=trans.speaker_id,
                    speaker_name=trans.speaker_name,
                    segments=[],
                    total_duration_ms=0
                )

            trans_data = TranscriptionData(
                meeting_id=trans.meeting_id,
                speaker_id=trans.speaker_id,
                speaker_name=trans.speaker_name,
                text=trans.text,
                timestamp_ms=trans.timestamp_ms,
                duration_ms=trans.duration_ms,
                language=None,
                confidence=None
            )

            speakers_dict[trans.speaker_id].segments.append(trans_data)
            speakers_dict[trans.speaker_id].total_duration_ms += trans.duration_ms

        transcript = MeetingTranscript(
            meeting_id=meeting.id,
            status=MeetingStatusEnum(meeting.status),
            speakers=speakers_dict,
            started_at=meeting.started_at,
            ended_at=meeting.ended_at
        )

        return transcript

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting transcript for {meeting_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/meetings/{meeting_id}/end")
async def end_meeting(meeting_id: str, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Meeting).filter(Meeting.id == meeting_id))
        meeting = result.scalar_one_or_none()

        if not meeting:
            raise HTTPException(status_code=404, detail="Meeting not found")

        if meeting.status == "ended":
            return JSONResponse(
                status_code=200,
                content={"status": "already_ended", "meeting_id": meeting_id}
            )

        meeting.status = "ended"
        meeting.ended_at = datetime.utcnow()
        await db.commit()

        logger.info(f"Meeting {meeting_id} ended")

        if settings.auto_summarize_on_end and summarizer:
            try:
                await generate_summary_internal(meeting_id, db)
            except Exception as e:
                logger.error(f"Failed to auto-generate summary: {e}")

        await ws_manager.broadcast_to_meeting(
            meeting_id,
            {"type": "meeting_ended", "meeting_id": meeting_id}
        )

        return JSONResponse(
            status_code=200,
            content={"status": "ended", "meeting_id": meeting_id}
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error ending meeting {meeting_id}: {e}", exc_info=True)
        await db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


async def generate_summary_internal(meeting_id: str, db: AsyncSession):
    if not summarizer:
        raise ValueError("Summarizer not initialized")

    result = await db.execute(
        select(Transcription)
        .filter(Transcription.meeting_id == meeting_id)
        .order_by(Transcription.timestamp_ms)
    )
    transcriptions = result.scalars().all()

    if not transcriptions:
        raise ValueError("No transcriptions found")

    transcript_parts = []
    participants = set()
    total_duration = 0

    for trans in transcriptions:
        speaker_name = trans.speaker_name or trans.speaker_id
        participants.add(speaker_name)
        transcript_parts.append(f"{speaker_name}: {trans.text}")
        total_duration += trans.duration_ms

    full_transcript = "\n".join(transcript_parts)

    summary_data = await summarizer.summarize_meeting(
        meeting_id=meeting_id,
        transcript=full_transcript,
        participants=list(participants),
        duration_ms=total_duration
    )

    db_summary = Summary(
        meeting_id=meeting_id,
        summary_text=summary_data.summary,
        key_points=summary_data.key_points,
        action_items=summary_data.action_items,
        participants=summary_data.participants,
        total_duration_ms=summary_data.total_duration_ms
    )
    db.add(db_summary)
    await db.commit()

    logger.info(f"Summary generated and stored for meeting {meeting_id}")


@app.post("/meetings/{meeting_id}/summary")
async def generate_summary(meeting_id: str, db: AsyncSession = Depends(get_db)):
    try:
        if not summarizer:
            raise HTTPException(
                status_code=503,
                detail="Summarization service not available. Check LLM API configuration."
            )

        result = await db.execute(select(Summary).filter(Summary.meeting_id == meeting_id))
        existing_summary = result.scalar_one_or_none()

        if existing_summary:
            return MeetingSummary(
                meeting_id=existing_summary.meeting_id,
                summary=existing_summary.summary_text,
                key_points=existing_summary.key_points,
                action_items=existing_summary.action_items,
                participants=existing_summary.participants,
                total_duration_ms=existing_summary.total_duration_ms,
                created_at=existing_summary.created_at
            )

        await generate_summary_internal(meeting_id, db)

        result = await db.execute(select(Summary).filter(Summary.meeting_id == meeting_id))
        db_summary = result.scalar_one()

        return MeetingSummary(
            meeting_id=db_summary.meeting_id,
            summary=db_summary.summary_text,
            key_points=db_summary.key_points,
            action_items=db_summary.action_items,
            participants=db_summary.participants,
            total_duration_ms=db_summary.total_duration_ms,
            created_at=db_summary.created_at
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating summary for {meeting_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/meetings/{meeting_id}/summary")
async def get_summary(meeting_id: str, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Summary).filter(Summary.meeting_id == meeting_id))
        summary = result.scalar_one_or_none()

        if not summary:
            raise HTTPException(status_code=404, detail="Summary not found")

        return MeetingSummary(
            meeting_id=summary.meeting_id,
            summary=summary.summary_text,
            key_points=summary.key_points,
            action_items=summary.action_items,
            participants=summary.participants,
            total_duration_ms=summary.total_duration_ms,
            created_at=summary.created_at
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting summary for {meeting_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.websocket("/ws/{meeting_id}")
async def websocket_endpoint(websocket: WebSocket, meeting_id: str):
    await ws_manager.connect(websocket, meeting_id)
    logger.info(f"WebSocket client connected to meeting {meeting_id}")

    try:
        while True:
            data = await websocket.receive_text()
            logger.debug(f"Received WebSocket message from {meeting_id}: {data}")

    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, meeting_id)
        logger.info(f"WebSocket client disconnected from meeting {meeting_id}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        reload=False
    )
