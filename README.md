# AI Audio Ingestion and Summarization Pipeline

Real-time audio transcription and meeting summarization using Whisper (local) and GPT-4. Built with FastAPI and Docker.

## Quick Start

```bash
# 1. Configure environment
cp .env.example .env
nano .env  # Add your OPENAI_API_KEY

# 2. Start services
docker compose build
docker compose up -d

# 3. Run test
python3 -m venv venv && source venv/bin/activate
pip install httpx numpy websockets
python3 test_websocket_full.py
```

## How it works

Two services work together: the Transcriber service runs Whisper locally to convert audio to text, then sends it to the Processing service which stores everything, streams updates via WebSocket, and generates summaries with GPT-4.

## Prerequisites

- Docker & Docker Compose
- Python 3.11+ (for testing)
- OpenAI API key

## Installation

### 1. Clone and Setup

```bash
cd technical-task
cp .env.example .env
```

### 2. Configure Environment

Edit `.env` and add your API key:

```bash
# OpenAI API Configuration
OPENAI_API_KEY=sk-your-actual-key-here
LLM_MODEL=gpt-4

# Whisper Configuration
WHISPER_MODEL=base
WHISPER_DEVICE=cpu
WHISPER_LANGUAGE=en
```

### 3. Build and Start

```bash
# Build Docker images
docker compose build

# Start services
docker compose up -d

# Check health
curl http://localhost:8000/health
curl http://localhost:8001/health
```

## Testing

### Automated WebSocket Test

This test demonstrates the complete real-time pipeline:

```bash
# Install dependencies
python3 -m venv venv
source venv/bin/activate
pip install httpx numpy websockets

# Run WebSocket test
python3 test_websocket_full.py
```

**What it does:**
1. Connects to WebSocket for real-time updates
2. Creates a test meeting
3. Sends 3 audio chunks (simulating speakers Alice, Bob, and Charlie)
4. Displays transcriptions as they arrive in real-time
5. Ends the meeting and closes the connection

### Manual Testing with Real Audio

To test with actual speech:

```bash
# Record 10 seconds of yourself speaking (macOS)
ffmpeg -f avfoundation -i ":0" -t 10 -ar 16000 -ac 1 -f s16le real_audio.raw

# Send for transcription
curl -X POST http://localhost:8001/transcribe \
  -F "meeting_id=real_meeting" \
  -F "speaker_id=speaker_001" \
  -F "speaker_name=Your Name" \
  -F "timestamp_ms=1000" \
  -F "duration_ms=10000" \
  -F "sample_rate=16000" \
  -F "audio_file=@real_audio.raw"

# Get transcript
curl http://localhost:8000/meetings/real_meeting/transcript | jq .
```

## API Documentation

**Interactive API Docs:**
- Processing Service: http://localhost:8000/docs
- Transcriber Service: http://localhost:8001/docs

### Key Endpoints

**Processing Service (Port 8000):**
```bash
POST   /meetings/{meeting_id}/start        # Start meeting
POST   /transcriptions                      # Store transcription
GET    /meetings/{meeting_id}/transcript    # Get transcript
POST   /meetings/{meeting_id}/end           # End meeting
POST   /meetings/{meeting_id}/summary       # Generate summary
GET    /meetings/{meeting_id}/summary       # Get summary
WS     /ws/{meeting_id}                     # WebSocket stream
GET    /health                               # Health check
GET    /metrics                              # Service metrics
```

**Transcriber Service (Port 8001):**
```bash
POST   /transcribe        # Transcribe audio chunk
GET    /health            # Health check
GET    /metrics           # Service metrics
```

### Example API Usage

```bash
# 1. Start a meeting
curl -X POST http://localhost:8000/meetings/meeting_123/start

# 2. Send audio for transcription
curl -X POST http://localhost:8001/transcribe \
  -F "meeting_id=meeting_123" \
  -F "speaker_id=speaker_001" \
  -F "speaker_name=John Doe" \
  -F "timestamp_ms=1000" \
  -F "duration_ms=2000" \
  -F "sample_rate=16000" \
  -F "audio_file=@audio.raw"

# 3. Get transcript
curl http://localhost:8000/meetings/meeting_123/transcript

# 4. End meeting and generate summary
curl -X POST http://localhost:8000/meetings/meeting_123/end
curl -X POST http://localhost:8000/meetings/meeting_123/summary
```

## Project Structure

```
technical-task/
├── services/
│   ├── transcriber/              # Whisper transcription service
│   │   ├── main.py               # FastAPI application
│   │   ├── whisper_service.py    # Whisper model wrapper
│   │   ├── config.py             # Configuration
│   │   ├── requirements.txt
│   │   └── Dockerfile
│   └── processing/               # Main processing service
│       ├── main.py               # FastAPI application
│       ├── database.py           # SQLAlchemy models
│       ├── summarizer.py         # LLM integration
│       ├── websocket_manager.py  # WebSocket handling
│       ├── config.py             # Configuration
│       ├── requirements.txt
│       └── Dockerfile
├── shared/                       # Shared utilities
│   ├── models/
│   │   └── schemas.py            # Pydantic models
│   └── utils/
│       ├── logging_config.py     # Structured logging
│       └── metrics.py            # Simple metrics tracking
├── docker-compose.yml            # Container orchestration
├── test_websocket_full.py        # WebSocket integration test
├── .env.example                  # Environment template
└── README.md
```


## Troubleshooting

### Services won't start
```bash
docker compose logs -f
docker compose restart
```

### Transcription timeouts
First transcription can take 30-60 seconds as Whisper model loads. Use a smaller model for faster startup:
```bash
# Edit .env: WHISPER_MODEL=tiny
docker compose restart transcriber
```

### Empty transcriptions
Random noise audio produces empty transcriptions (expected behavior). Use real speech audio for actual transcriptions.

### Summarization fails
Ensure your API key is valid:
```bash
docker compose exec processing env | grep OPENAI_API_KEY
docker compose restart processing
```

## Monitoring

```bash
# View logs
docker compose logs -f

# Check metrics
curl http://localhost:8000/metrics
curl http://localhost:8001/metrics

# Monitor specific service
docker compose logs -f transcriber
```

## Cleanup

```bash
# Stop services
docker compose down

# Remove all data
docker compose down -v
rm -rf data/
```

## License

Built as part of a technical assessment.