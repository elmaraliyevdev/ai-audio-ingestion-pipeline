import sys, os, json, time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from openai import AsyncOpenAI
from config import settings
from shared.utils.logging_config import get_logger
from shared.models.schemas import MeetingSummary
from shared.utils.metrics import get_metrics

logger = get_logger(__name__)
metrics = get_metrics()


class LLMSummarizer:
    def __init__(self):
        if not settings.openai_api_key:
            raise ValueError("OpenAI API key not configured")

        self.client = AsyncOpenAI(api_key=settings.openai_api_key)
        self.model = settings.llm_model or "gpt-4"

        logger.info("Initialized LLM summarizer: model=%s" % self.model)

    async def summarize_meeting(self, mtg_id, transcript, participants, dur_ms):
        t_start = time.time()

        try:
            logger.info("Generating summary for %s" % mtg_id)

            dur_str = self._fmt_duration(dur_ms)

            prompt = settings.summary_prompt_template.format(
                participants=", ".join(participants),
                duration=dur_str,
                transcript=transcript
            )

            summary_data = await self._summarize_openai(prompt)

            sum_obj = MeetingSummary(
                meeting_id=mtg_id,
                summary=summary_data.get("summary", ""),
                key_points=summary_data.get("key_points", []),
                action_items=summary_data.get("action_items", []),
                participants=participants,
                total_duration_ms=dur_ms
            )

            elapsed = (time.time() - t_start) * 1000
            metrics.record_time("llm_summarization", elapsed)
            metrics.increment("summaries_generated")

            logger.info("Summary generated for %s" % mtg_id)
            return sum_obj

        except Exception as e:
            logger.error("Failed to generate summary: %s" % str(e))
            raise

    async def _summarize_openai(self, prompt):
        resp = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful assistant that summarizes meeting transcripts. "
                               "Always respond with valid JSON containing summary, key_points, and action_items."
                },
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            response_format={"type": "json_object"}
        )

        content = resp.choices[0].message.content
        try:
            data = json.loads(content)
            return data
        except:
            logger.error("Failed to parse response")
            return {"summary": "Error generating summary", "key_points": [], "action_items": []}

    def _fmt_duration(self, dur_ms):
        secs = dur_ms // 1000
        mins = secs // 60
        hrs = mins // 60

        if hrs > 0:
            return "%dh %dm" % (hrs, mins % 60)
        elif mins > 0:
            return "%dm %ds" % (mins, secs % 60)
        else:
            return "%ds" % secs
