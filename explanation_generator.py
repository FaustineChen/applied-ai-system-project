from typing import Dict, List, Optional

from gemini_client import GeminiClient
from rag_evidence_finder import RAGEvidenceFinder
from song import Song


class ExplanationGenerator:
    """Coordinates RAG lookup, cross-list evidence dedup, and LLM generation
    for a full recommendation list."""

    def __init__(self, evidence_finder: RAGEvidenceFinder, llm_client: GeminiClient):
        self.evidence_finder = evidence_finder
        self.llm_client = llm_client

    def generate_for_list(self, songs: List[Song], user_id: str) -> Dict[int, str]:
        """For each song in the list, pick a not-yet-used evidence song (if any)
        and generate its explanation. Returns {song_id: explanation_text}."""
        ...

    def _select_evidence(
        self, song: Song, user_id: str, used_evidence: set
    ) -> Optional[Song]:
        """Query find_evidence for this song, then return the best-ranked
        candidate not already in `used_evidence` (best, then second-best).
        Returns None if both are already used or no evidence exists."""
        ...