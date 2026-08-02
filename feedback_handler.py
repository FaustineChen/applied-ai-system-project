from datetime import datetime
from typing import Dict, Literal

from constants import ADJUSTMENT_STEP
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
        """On dislike, find the feature(s) with the smallest gap to target (it
        matched but still failed to satisfy the user) and lower its weight.
        When multiple features tie for the smallest gap, the adjustment step
        is split evenly across all of them. Returns current_weights unchanged
        if target is empty."""
        if not target:
            return dict(current_weights)

        updated_weights = dict(current_weights)
        smallest_gap = None
        selected_features = []

        for feature, target_value in target.items():
            if feature not in updated_weights:
                continue
            gap = abs(target_value - getattr(disliked_song, feature, 0.0))
            if smallest_gap is None or gap < smallest_gap:
                smallest_gap = gap
                selected_features = [feature]
            elif gap == smallest_gap:
                selected_features.append(feature)

        if not selected_features:
            return updated_weights

        step = ADJUSTMENT_STEP / len(selected_features)
        for feature in selected_features:
            updated_weights[feature] = round(
                max(0.0, updated_weights[feature] - step),
                2,
            )
        return updated_weights