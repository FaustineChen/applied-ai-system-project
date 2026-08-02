import logging
import os
from typing import Optional
from dotenv import load_dotenv
from google import genai

from song import Song

load_dotenv()

logger = logging.getLogger(__name__)
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("[GeminiClient] %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


class GeminiClient:
    """Thin wrapper around the Gemini API. Degrades gracefully — if no API key
    is set or the client fails to initialize, has_llm is False and callers
    should fall back to template-based explanations instead of raising."""

    def __init__(self):
        """Try to initialize the Gemini client from GEMINI_API_KEY. Never raises;
        sets self.has_llm to indicate whether LLM calls are available."""
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            self.client = None
            self.has_llm = False
            return
        try:
            self.client = genai.Client(api_key=api_key)
            self.has_llm = True
        except Exception:
            self.client = None
            self.has_llm = False

    def generate_explanation(
        self, song: Song, evidence: Song, base_explanation: Optional[str] = None
    ) -> str:
        """Call the LLM to turn a song, its RAG evidence, and the numeric
        score explanation into a natural-language reason. Falls back to a concise
        template when the LLM is unavailable or the API call fails."""
        if not self.has_llm or self.client is None:
            logger.info("LLM unavailable (no API key or client init failed) -> using template fallback")
            return self._fallback_explanation(song, evidence)

        try:
            prompt = self._build_prompt(song, evidence, base_explanation)
            response = self.client.models.generate_content(
                model="gemini-flash-lite-latest",
                contents=prompt,
            )
            text = getattr(response, "text", None)
            if text:
                logger.info("LLM call succeeded -> using generated explanation")
                return text.strip()
            logger.info("LLM call returned empty text -> using template fallback")
        except Exception as exc:
            logger.info("LLM call failed (%s) -> using template fallback", exc)

        return self._fallback_explanation(song, evidence)

    def _build_prompt(
        self, song: Song, evidence: Song, base_explanation: Optional[str] = None
    ) -> str:
        base_context = ""
        if base_explanation:
            base_context = (
                f" The numeric reasoning is: {base_explanation}."
            )

        evidence_text = f"{evidence.title} by {evidence.artist}"
        return (
            f"Write one short sentence explaining why the song '{song.title}' by "
            f"{song.artist} is a good recommendation for a user who liked "
            f"{evidence_text}.{base_context} Use the evidence song and the numeric reasoning to make the explanation sound helpful."
        )

    def _fallback_explanation(self, song: Song, evidence: Song) -> str:
        if evidence.genre == song.genre:
            return (
                "this fits your taste, and it shares the "
                f"same {song.genre} style as {evidence.title} by {evidence.artist}, which you liked before."
            )

        return (
            "this is a strong fit for your taste, and its "
            f"features are close to {evidence.title} by {evidence.artist}, which you liked before."
        )