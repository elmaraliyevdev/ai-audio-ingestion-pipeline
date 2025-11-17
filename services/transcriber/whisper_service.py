import sys
import os
import asyncio
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import whisper
import numpy as np
from shared.utils.logging_config import get_logger
from shared.utils.metrics import get_metrics

logger = get_logger(__name__)
metrics = get_metrics()


class WhisperTranscriber:
    def __init__(self, model_name="base", device="cpu", language="en"):
        self.model_name = model_name
        self.device = device
        self.language = language
        self.model = None
        self._semaphore = asyncio.Semaphore(4)  # limit to 4 concurrent requests

    async def load_model(self):
        if self.model is not None:
            return

        logger.info(f"Loading Whisper {self.model_name}")
        # run in thread pool since whisper.load_model is blocking
        loop = asyncio.get_event_loop()
        self.model = await loop.run_in_executor(
            None,
            whisper.load_model,
            self.model_name,
            self.device
        )
        logger.info("Model loaded")

    def _audio_bytes_to_array(self, audio_bytes, sr):
        # convert PCM bytes to numpy array
        audio_int16 = np.frombuffer(audio_bytes, dtype=np.int16)
        audio_float = audio_int16.astype(np.float32) / 32768.0

        # TODO: add resampling if sr != 16000
        if sr != 16000:
            logger.warning("Sample rate is %d, expected 16000" % sr)

        return audio_float

    async def transcribe(self, audio_data, sample_rate=16000, speaker_id=None):
        if self.model is None:
            raise RuntimeError("Model not loaded")

        async with self._semaphore:
            t0 = time.time()

            audio_arr = self._audio_bytes_to_array(audio_data, sample_rate)
            dur = len(audio_arr) / sample_rate

            logger.info("Transcribing %.1fs from %s" % (dur, speaker_id))

            # run in threadpool
            loop = asyncio.get_event_loop()
            result = await loop.run_in_executor(None, self._transcribe_sync, audio_arr)

            elapsed = (time.time() - t0) * 1000  # convert to ms
            metrics.record_time("whisper_transcription", elapsed)
            metrics.increment("transcriptions_completed")

            return result

    def _transcribe_sync(self, audio_arr):
        opts = {"fp16": False, "verbose": False}

        if self.language:
            opts["language"] = self.language

        result = self.model.transcribe(audio_arr, **opts)

        return {
            "text": result.get("text", "").strip(),
            "language": result.get("language"),
            "segments": result.get("segments", []),
        }
