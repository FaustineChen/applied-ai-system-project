from typing import Dict, List

from interaction_log_store import InteractionLogStore
from song import Song


class RAGEvidenceFinder:
    """Given one song and a user, finds the most relevant liked songs from that
    user's history to use as evidence in the recommendation explanation.
    Genre match is tried first; feature similarity fills in when genre
    matches are missing. Stateless across calls — dedup lives elsewhere."""

    def __init__(self, history_store: InteractionLogStore, song_lookup: Dict[int, Song]):
        """Store the log reader and an id-to-Song lookup used to resolve
        song_id references in history into full Song objects."""
        self.history_store = history_store
        self.song_lookup = song_lookup

    def find_evidence(self, song: Song, user_id: str) -> List[Song]:
        """Return up to 2 liked songs from this user's history, ranked as
        evidence for recommending `song`: genre matches first (closest by
        feature distance), falling back to feature-distance ranking across
        all liked songs if genre matches are insufficient."""
        ...

    def feature_distance(self, song_a: Song, song_b: Song) -> float:
        """Sum of absolute differences across energy/danceability/acousticness/
        valence between two songs — lower means more similar."""
        ...