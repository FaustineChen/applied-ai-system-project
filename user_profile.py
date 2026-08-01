from dataclasses import dataclass
from typing import Optional
 
 
@dataclass
class UserProfile:
    """This session's user preferences. All fields except user_id are optional,
    since a user is not required to specify every preference."""
 
    user_id: str
    favorite_genre: Optional[str] = None
    favorite_mood: Optional[str] = None
    target_energy: Optional[float] = None
    target_danceability: Optional[float] = None
    likes_acoustic: Optional[bool] = None