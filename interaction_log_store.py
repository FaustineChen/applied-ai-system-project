from typing import List, Optional

from interaction_log import InteractionLog
from user_profile import UserProfile


class InteractionLogStore:
    """Reads and writes InteractionLog records. Owns the only copy of interaction
    history; no other class should know how/where logs are persisted."""

    def save_interaction(self, log: InteractionLog) -> None:
        """Persist one interaction log entry."""
        ...

    def get_history_by_user(self, user_id: str) -> List[InteractionLog]:
        """Return all interaction logs for this user, across all sessions."""
        ...

    def get_liked_by_user(self, user_id: str) -> List[InteractionLog]:
        """Return only the 'liked' interaction logs for this user."""
        ...

    def get_last_preferences(self, user_id: str) -> Optional[UserProfile]:
        """Look up this user's most recent session and return the mood/genre/
        feature preferences used, so they can be offered as a default this
        session. Returns None if the user has no prior history."""
        ...