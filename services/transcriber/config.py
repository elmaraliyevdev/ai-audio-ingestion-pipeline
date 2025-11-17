from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    service_name: str = "transcriber"
    host: str = "0.0.0.0"
    port: int = 8001
    log_level: str = "INFO"

    whisper_model: str = "base"
    whisper_device: str = "cpu"
    whisper_language: str = "en"

    processing_service_url: str = "http://processing:8000"

    max_concurrent_transcriptions: int = 4
    audio_chunk_timeout: int = 30

    class Config:
        env_file = ".env"


settings = Settings()
