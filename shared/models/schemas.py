from enum import Enum
from typing import Optional
from pydantic import BaseModel
from datetime import datetime


class MeetingStatus(str, Enum):
    ACTIVE = "active"
    ENDED = "ended"
    PROCESSING = "processing"


class AudioChunkData(BaseModel):
    meeting_id: str
    speaker_id: str
    speaker_name: Optional[str] = None
    audio_data: bytes
    timestamp_ms: int
    duration_ms: int
    sample_rate: int = 16000


class TranscriptionData(BaseModel):
    meeting_id: str
    speaker_id: str
    speaker_name: Optional[str] = None
    text: str
    timestamp_ms: int
    duration_ms: int
    confidence: Optional[float] = None
    language: Optional[str] = None


class SpeakerTranscript(BaseModel):
    speaker_id: str
    speaker_name: Optional[str] = None
    segments: list[TranscriptionData] = []
    total_duration_ms: int = 0

    def add_segment(self, transcription):
        self.segments.append(transcription)
        self.total_duration_ms += transcription.duration_ms

    def get_full_text(self):
        return " ".join([seg.text for seg in self.segments if seg.text])


class MeetingSummary(BaseModel):
    meeting_id: str
    summary: str
    key_points: list[str] = []
    action_items: list[str] = []
    participants: list[str] = []
    total_duration_ms: int
    created_at: datetime = None

    def __init__(self, **data):
        if 'created_at' not in data or data['created_at'] is None:
            data['created_at'] = datetime.utcnow()
        super().__init__(**data)


class MeetingTranscript(BaseModel):
    meeting_id: str
    status: MeetingStatus = MeetingStatus.ACTIVE
    speakers: dict = {}
    started_at: datetime
    ended_at: Optional[datetime] = None
    summary: Optional[MeetingSummary] = None

    def add_transcription(self, transcription):
        speaker_id = transcription.speaker_id
        if speaker_id not in self.speakers:
            self.speakers[speaker_id] = SpeakerTranscript(
                speaker_id=speaker_id,
                speaker_name=transcription.speaker_name
            )
        self.speakers[speaker_id].add_segment(transcription)


class HealthStatus(BaseModel):
    status: str
    service: str
    timestamp: datetime
    details: Optional[dict] = None
