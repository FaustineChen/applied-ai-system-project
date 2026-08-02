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

    def generate_for_list(
        self, songs: List[Song], user_id: str, base_explanations: Optional[Dict[int, str]] = None
    ) -> Dict[int, str]:
        """For each song in the list, pick a not-yet-used evidence song (if any)
        and generate its explanation. Returns {song_id: explanation_text}."""
        explanations: Dict[int, str] = {}
        used_evidence = set()
        for song in songs:
            evidence = self._select_evidence(song, user_id, used_evidence)
            base_explanation = None
            if base_explanations is not None:
                base_explanation = base_explanations.get(song.id)
            explanations[song.id] = self._build_explanation(song, evidence, base_explanation)
            if evidence is not None:
                used_evidence.add(evidence.id)
        return explanations

    def _select_evidence(
        self, song: Song, user_id: str, used_evidence: set
    ) -> Optional[Song]:
        """Query find_evidence for this song, then return the best-ranked
        candidate not already in `used_evidence` (best, then second-best).
        Returns None if both are already used or no evidence exists."""
        evidence_candidates = self.evidence_finder.find_evidence(song, user_id)
        for candidate in evidence_candidates:
            if candidate.id not in used_evidence:
                return candidate
        return None

    def _build_explanation(
        self, song: Song, evidence: Optional[Song], base_explanation: Optional[str] = None
    ) -> str:
        if evidence is None:
            return "no additional history evidence available."

        if self.llm_client is None:
            return "no additional history evidence available."

        try:
            explanation = self.llm_client.generate_explanation(song, evidence, base_explanation)
            if explanation:
                return explanation
        except Exception:
            pass

        return "no additional history evidence available."