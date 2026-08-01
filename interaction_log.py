from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Literal, Optional


@dataclass
class InteractionLog:
    """A record of one feedback event: which song, what the user thought of it,
    and what preferences/weights were active at the time."""

    user_id: str
    song_id: int
    feedback: Literal["liked", "disliked"]
    timestamp: datetime
    weights_used: Dict[str, float]
    mood_used: Optional[str] = None
    genre_used: Optional[str] = None