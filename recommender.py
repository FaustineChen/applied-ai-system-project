from typing import Dict, List, Tuple

from constants import WEIGHTS, DEFAULT_VALENCE_TARGET, EXPLORE_RATIO, MIN_N_FOR_EXPLORE, ARTIST_PENALTY_STEP
from interaction_log import InteractionLog
from song import Song
from user_profile import UserProfile


class Recommender:
    """Filters and ranks songs for a user: excludes already-rated songs, applies
    the 80/20 exploit/explore split with a feature-similarity fallback, and
    produces the baseline numeric explanation for each recommendation."""

    def __init__(self, songs: List[Song]):
        """Store the full song catalog and build id/dict lookups used by scoring."""
        self.songs = songs
        self._song_dicts = [song.__dict__ for song in songs]
        self._by_id = {song.id: song for song in songs}

    def compute_target(self, user: UserProfile) -> Dict[str, float]:
        """Convert the user's preferences into a target dict — only features
        the user actually specified (directly or via mood) appear as keys."""
        ...

    def score_song(
        self, user: UserProfile, song: Song, weights: Dict[str, float] = WEIGHTS
    ) -> Tuple[float, List[str]]:
        """Score one song against the user's target using the given weights.
        Returns the weighted score and a list of human-readable reasons."""
        ...

    def recommend_songs(
        self,
        user: UserProfile,
        history: List[InteractionLog],
        k: int = 5,
        apply_artist_penalty: bool = True,
    ) -> List[Tuple[Song, float, str]]:
        """Core ranking pipeline: exclude already-rated songs, then fill the
        list with 80% exploit / 20% explore, falling back to pure feature
        similarity if the filtered candidate pool is too small."""
        ...

    def recommend(
        self,
        user: UserProfile,
        history: List[InteractionLog],
        k: int = 5,
        apply_artist_penalty: bool = True,
    ) -> List[Tuple[Song, float, str]]:
        """Public entry point — calls recommend_songs and returns its result."""
        ...

    def explain_recommendation(self, user: UserProfile, song: Song) -> str:
        """Produce the baseline numeric explanation for one song (no RAG evidence)."""
        ...