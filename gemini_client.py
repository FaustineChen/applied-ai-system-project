import os
from typing import Optional
from google import genai

from song import Song


class GeminiClient:
    """Thin wrapper around the Gemini API. Degrades gracefully — if no API key
    is set or the client fails to initialize, has_llm is False and callers
    should fall back to numeric-only explanations instead of raising."""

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

    def generate_explanation(self, song: Song, evidence: Optional[Song]) -> str:
        """Call the LLM to turn a song's numeric explanation plus (optional)
        RAG evidence into one natural-language sentence. Must not invent
        songs or genres beyond what's passed in `evidence`."""
        ...