from dataclasses import dataclass
 
@dataclass
class Song:
    """A single track and its audio features, as loaded from the song dataset."""
 
    id: int
    title: str
    artist: str
    genre: str
    mood: str
    energy: float
    tempo_bpm: float
    valence: float
    danceability: float
    acousticness: float
 