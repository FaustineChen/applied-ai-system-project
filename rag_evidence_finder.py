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
        liked_logs = self.history_store.get_liked_by_user(user_id)
        liked_songs = [self.song_lookup[log.song_id] for log in liked_logs if log.song_id in self.song_lookup]

        if not liked_songs:
            return []

        genre_matches = [candidate for candidate in liked_songs if candidate.genre == song.genre]

        if len(genre_matches) >= 2:
            ranked = sorted(
                genre_matches,
                key=lambda candidate: (self.feature_distance(candidate, song), candidate.title),
            )
            return ranked[:2]

        if len(genre_matches) == 1:
            best = genre_matches[0]
            rest = [candidate for candidate in liked_songs if candidate is not best]
            ranked_rest = sorted(
                rest,
                key=lambda candidate: (self.feature_distance(candidate, song), candidate.title),
            )
            evidence = [best]
            if ranked_rest:
                evidence.append(ranked_rest[0])
            return evidence

        ranked = sorted(
            liked_songs,
            key=lambda candidate: (self.feature_distance(candidate, song), candidate.title),
        )
        return ranked[:2]

    def feature_distance(self, song_a: Song, song_b: Song) -> float:
        """Sum of absolute differences across energy/danceability/acousticness/
        valence between two songs — lower means more similar."""
        return sum(
            [
                abs(song_a.energy - song_b.energy),
                abs(song_a.danceability - song_b.danceability),
                abs(song_a.acousticness - song_b.acousticness),
                abs(song_a.valence - song_b.valence),
            ]
        )