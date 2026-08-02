import json
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from interaction_log import InteractionLog
from user_profile import UserProfile


class InteractionLogStore:
    """Reads and writes InteractionLog records. Owns the only copy of interaction
    history; no other class should know how/where logs are persisted."""

    def __init__(self, file_path: Optional[str] = None):
        self.file_path = Path(file_path or "data/interaction_logs.json")
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.file_path.exists():
            self.file_path.write_text("[]", encoding="utf-8")

    def save_interaction(self, log: InteractionLog) -> None:
        """Persist one interaction log entry."""
        entries = self._read_entries()
        entries.append(self._serialize(log))
        self.file_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")

    def get_history_by_user(self, user_id: str) -> List[InteractionLog]:
        """Return all interaction logs for this user, across all sessions."""
        entries = self._read_entries()
        return [
            self._deserialize(entry)
            for entry in entries
            if entry.get("user_id") == user_id
        ]

    def get_liked_by_user(self, user_id: str) -> List[InteractionLog]:
        """Return only the 'liked' interaction logs for this user."""
        return [entry for entry in self.get_history_by_user(user_id) if entry.feedback == "liked"]

    def get_last_preferences(self, user_id: str) -> Optional[UserProfile]:
        """Look up this user's most recent session and return the mood/genre/
        feature preferences used, so they can be offered as a default this
        session. Returns None if the user has no prior history."""
        history = self.get_history_by_user(user_id)
        if not history:
            return None

        latest = history[-1]
        return UserProfile(
            user_id=user_id,
            favorite_genre=latest.genre_used,
            favorite_mood=latest.mood_used,
            target_energy=None,
            target_danceability=None,
            likes_acoustic=None,
        )

    def _read_entries(self) -> List[dict]:
        if not self.file_path.exists():
            return []
        with self.file_path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _serialize(self, log: InteractionLog) -> dict:
        timestamp = log.timestamp.isoformat() if log.timestamp is not None else None
        return {
            "user_id": log.user_id,
            "song_id": log.song_id,
            "feedback": log.feedback,
            "timestamp": timestamp,
            "weights_used": log.weights_used,
            "mood_used": log.mood_used,
            "genre_used": log.genre_used,
        }

    def _deserialize(self, entry: dict) -> InteractionLog:
        timestamp_value = entry.get("timestamp")
        timestamp = datetime.fromisoformat(timestamp_value) if timestamp_value else None
        return InteractionLog(
            user_id=entry["user_id"],
            song_id=entry["song_id"],
            feedback=entry["feedback"],
            timestamp=timestamp,
            weights_used=entry.get("weights_used", {}),
            mood_used=entry.get("mood_used"),
            genre_used=entry.get("genre_used"),
        )