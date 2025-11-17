from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Application configuration loaded from environment variables.
    Defaults are provided for local development.
    """

    # Basic service info
    service_name: str = "processing"
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"

    # Database configuration
    database_url: str = "sqlite+aiosqlite:///./meetings.db"

    # LLM / OpenAI settings
    openai_api_key: str | None = None
    llm_model: str = "gpt-4"

    # Redis (disabled for now, but keeping the config for future features)
    redis_url: str | None = None
    use_redis: bool = False

    # WebSocket heartbeat settings
    websocket_ping_interval: int = 30
    websocket_ping_timeout: int = 10

    # Auto-summarization settings
    auto_summarize_on_end: bool = True
    summary_prompt_template: str = (
        "Please summarize the following meeting transcript.\n"
        "Include the main discussion points, action items, and decisions.\n\n"
        "Participants: {participants}\n"
        "Duration: {duration}\n\n"
        "Transcript:\n"
        "{transcript}\n\n"
        "Provide the output in JSON format:\n"
        "{\n"
        '    "summary": "brief overview",\n'
        '    "key_points": ["point 1", "point 2"],\n'
        '    "action_items": ["action 1", "action 2"]\n'
        "}\n"
        ""
    )

    class Config:
        env_file = ".env"


settings = Settings()