from datetime import datetime
from typing import Dict, Literal

from interaction_log import InteractionLog
from interaction_log_store import InteractionLogStore
from user_profile import UserProfile


class FeedbackHandler:
    """Records user feedback and computes session-scoped weight adjustments
    when a song is disliked. Never touches ranking scores directly."""

    def __init__(self, history_store: InteractionLogStore):
        self.history_store = history_store

    def log_feedback(
        self,
        user: UserProfile,
        song_id: int,
        feedback: Literal["liked", "disliked"],
        weights_used: Dict[str, float],
    ) -> None:
        """Build an InteractionLog for this feedback event and save it."""
        log = InteractionLog(
            user_id=user.user_id,
            song_id=song_id,
            feedback=feedback,
            timestamp=datetime.now(),
            weights_used=weights_used,
            mood_used=user.favorite_mood,
            genre_used=user.favorite_genre,
        )
        self.history_store.save_interaction(log)

    def adjust_weight(
        self,
        disliked_song,
        target: Dict[str, float],
        current_weights: Dict[str, float],
    ) -> Dict[str, float]:
        """On dislike, find the feature with the smallest gap to target (it
        matched but still failed to satisfy the user) and lower its weight.
        Returns current_weights unchanged if target is empty."""
        ...