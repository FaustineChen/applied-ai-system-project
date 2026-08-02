import csv
from typing import Dict, List, Tuple

from constants import (
    ARTIST_PENALTY_STEP,
    DEFAULT_VALENCE_TARGET,
    EXPLORE_RATIO,
    MIN_N_FOR_EXPLORE,
    MOOD_TO_VALENCE,
    WEIGHTS,
)
from interaction_log import InteractionLog
from song import Song
from user_profile import UserProfile


def load_songs(csv_path: str) -> List[Song]:
    """Load songs from a CSV file into Song objects."""
    songs: List[Song] = []
    with open(csv_path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            songs.append(
                Song(
                    id=int(row["id"]),
                    title=row["title"],
                    artist=row["artist"],
                    genre=row["genre"],
                    mood=row["mood"],
                    energy=float(row["energy"]),
                    tempo_bpm=float(row["tempo_bpm"]),
                    valence=float(row["valence"]),
                    danceability=float(row["danceability"]),
                    acousticness=float(row["acousticness"]),
                )
            )
    return songs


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
        target: Dict[str, float] = {}
        if user.target_energy is not None:
            target["energy"] = user.target_energy
        if user.target_danceability is not None:
            target["danceability"] = user.target_danceability
        if user.likes_acoustic is not None:
            target["acousticness"] = 1.0 if user.likes_acoustic else 0.0
        if user.favorite_mood:
            target["valence"] = MOOD_TO_VALENCE.get(
                user.favorite_mood.lower(), DEFAULT_VALENCE_TARGET
            )
        return target

    def score_song(
        self, user: UserProfile, song: Song, weights: Dict[str, float] | None = None
    ) -> Tuple[float, List[str]]:
        """Score one song against the user's target using the given weights.
        Returns the weighted score and a list of human-readable reasons."""
        target = self.compute_target(user)
        active_weights = dict(WEIGHTS if weights is None else weights)
        weighted_sum = 0.0
        reasons: List[str] = []

        if "energy" in target:
            energy_score = 1 - abs(target["energy"] - song.energy)
            weighted_sum += active_weights.get("energy", 0.0) * energy_score
            reasons.append(f"energy match ({energy_score:.2f})")

        if "danceability" in target:
            dance_score = 1 - abs(target["danceability"] - song.danceability)
            weighted_sum += active_weights.get("danceability", 0.0) * dance_score
            reasons.append(f"danceability match ({dance_score:.2f})")

        if "acousticness" in target:
            acoustic_score = song.acousticness if target["acousticness"] >= 0.5 else 1 - song.acousticness
            weighted_sum += active_weights.get("acousticness", 0.0) * acoustic_score
            reasons.append(f"acoustic preference match ({acoustic_score:.2f})")

        if "valence" in target:
            valence_score = 1 - abs(target["valence"] - song.valence)
            weighted_sum += active_weights.get("valence", 0.0) * valence_score
            reasons.append(f"mood-derived valence match ({valence_score:.2f})")

        return round(weighted_sum, 4), reasons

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
        if k <= 0:
            return []

        seen_ids = {entry.song_id for entry in history}
        candidates = [song for song in self.songs if song.id not in seen_ids]
        if not candidates:
            return []

        if k < MIN_N_FOR_EXPLORE:
            n_exploit, n_explore = k, 0
        else:
            n_explore = max(1, round(k * EXPLORE_RATIO))
            n_exploit = k - n_explore

        exploit_pool = [song for song in candidates if self._passes_exploit_filter(user, song)]
        explore_pool = [song for song in candidates if self._passes_explore_filter(user, song)]

        ranked_exploit = self._rank_pool(user, exploit_pool)
        ranked_explore = self._rank_pool(user, explore_pool)

        artist_counts: Dict[str, int] = {}
        selected: List[Tuple[Song, float, str]] = []
        selected.extend(
            self._select_top_n(ranked_exploit, n_exploit, artist_counts, apply_artist_penalty, user)
        )
        selected.extend(
            self._select_top_n(ranked_explore, n_explore, artist_counts, apply_artist_penalty, user)
        )

        used_ids = {song.id for song, _score, _explanation in selected}
        shortfall = k - len(selected)
        if shortfall > 0:
            leftovers = [
                (song, score, explanation)
                for song, score, explanation in ranked_exploit + ranked_explore
                if song.id not in used_ids
            ]
            selected.extend(
                self._select_top_n(leftovers, shortfall, artist_counts, apply_artist_penalty, user)
            )

        if len(selected) < k:
            remaining = [song for song in candidates if song.id not in used_ids]
            fallback_ranked = self._rank_pool(user, remaining)
            selected.extend(
                self._select_top_n(fallback_ranked, k - len(selected), artist_counts, apply_artist_penalty, user)
            )

        return selected[:k]

    def recommend(
        self,
        user: UserProfile,
        history: List[InteractionLog],
        k: int = 5,
        apply_artist_penalty: bool = True,
    ) -> List[Tuple[Song, float, str]]:
        """Public entry point — calls recommend_songs and returns its result."""
        return self.recommend_songs(user, history, k=k, apply_artist_penalty=apply_artist_penalty)

    def recommend_with_metadata(
        self,
        user: UserProfile,
        history: List[InteractionLog],
        k: int = 5,
        apply_artist_penalty: bool = True,
    ) -> List[Tuple[Song, float, str, str]]:
        """Return recommendations with tier metadata for CLI display."""
        if k <= 0:
            return []

        seen_ids = {entry.song_id for entry in history}
        candidates = [song for song in self.songs if song.id not in seen_ids]
        if not candidates:
            return []

        if k < MIN_N_FOR_EXPLORE:
            n_exploit, n_explore = k, 0
        else:
            n_explore = max(1, round(k * EXPLORE_RATIO))
            n_exploit = k - n_explore

        exploit_pool = [song for song in candidates if self._passes_exploit_filter(user, song)]
        explore_pool = [song for song in candidates if self._passes_explore_filter(user, song)]

        ranked_exploit = self._rank_pool(user, exploit_pool)
        ranked_explore = self._rank_pool(user, explore_pool)

        artist_counts: Dict[str, int] = {}
        selected: List[Tuple[Song, float, str, str]] = []
        selected.extend(
            self._select_top_n_with_tier(ranked_exploit, n_exploit, artist_counts, apply_artist_penalty, user, "Exploit")
        )
        selected.extend(
            self._select_top_n_with_tier(ranked_explore, n_explore, artist_counts, apply_artist_penalty, user, "Explore")
        )

        used_ids = {song.id for song, _score, _explanation, _tier in selected}
        shortfall = k - len(selected)
        if shortfall > 0:
            leftovers = [
                (song, score, explanation, "Fallback")
                for song, score, explanation in ranked_exploit + ranked_explore
                if song.id not in used_ids
            ]
            selected.extend(
                self._select_top_n_with_tier_from_items(leftovers, shortfall, artist_counts, apply_artist_penalty, user)
            )

        if len(selected) < k:
            remaining = [song for song in candidates if song.id not in used_ids]
            fallback_ranked = self._rank_pool(user, remaining)
            selected.extend(
                self._select_top_n_with_tier_from_items(
                    [(song, score, explanation, "Fallback") for song, score, explanation in fallback_ranked],
                    k - len(selected),
                    artist_counts,
                    apply_artist_penalty,
                    user,
                )
            )

        return selected[:k]

    def explain_recommendation(self, user: UserProfile, song: Song) -> str:
        """Produce the baseline numeric explanation for one song (no RAG evidence)."""
        score, reasons = self.score_song(user, song)
        if reasons:
            return "\n".join(reasons)
        return "no preference data available to compare."

    def _passes_exploit_filter(self, user: UserProfile, song: Song) -> bool:
        if not user.favorite_genre and not user.favorite_mood:
            return False
        if user.favorite_genre and song.genre != user.favorite_genre:
            return False
        if user.favorite_mood and song.mood != user.favorite_mood:
            return False
        return True

    def _passes_explore_filter(self, user: UserProfile, song: Song) -> bool:
        genre = user.favorite_genre
        mood = user.favorite_mood
        strategy_a = bool(genre) and song.genre == genre and (not mood or song.mood != mood)
        strategy_b = bool(mood) and song.mood == mood and (not genre or song.genre != genre)
        return strategy_a or strategy_b

    def _rank_pool(self, user: UserProfile, songs: List[Song]) -> List[Tuple[Song, float, str]]:
        ranked: List[Tuple[Song, float, str]] = []
        for song in songs:
            score, reasons = self.score_song(user, song)
            ranked.append((song, score, "; ".join(reasons)))
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked

    def _select_top_n(
        self,
        ranked: List[Tuple[Song, float, str]],
        n: int,
        artist_counts: Dict[str, int],
        apply_artist_penalty: bool,
        user: UserProfile,
    ) -> List[Tuple[Song, float, str]]:
        if n <= 0 or not ranked:
            return []

        remaining = list(ranked)
        picked = []
        for _ in range(min(n, len(remaining))):
            best_idx = 0
            best_adjusted = None
            best_item = None
            for idx, item in enumerate(remaining):
                song, score, explanation = item
                penalty = ARTIST_PENALTY_STEP * artist_counts.get(song.artist, 0)
                adjusted = round(score - penalty, 4) if apply_artist_penalty else score

                if best_adjusted is None or adjusted > best_adjusted:
                    best_idx = idx
                    best_adjusted = adjusted
                    best_item = (song, adjusted, explanation)

            if best_item is None:
                break

            item = remaining.pop(best_idx)
            song, score, explanation = item
            artist = song.artist
            previous_count = artist_counts.get(artist, 0)
            artist_counts[artist] = previous_count + 1

            if apply_artist_penalty:
                penalty = ARTIST_PENALTY_STEP * previous_count
                score = round(score - penalty, 4)
                explanation = self.explain_recommendation(user, song)
                if previous_count > 0:
                    explanation = f"{explanation}\nrepeat-artist penalty ({-penalty:.3f})"

            picked.append((song, score, explanation))

        return picked

    def _select_top_n_with_tier(
        self,
        ranked: List[Tuple[Song, float, str]],
        n: int,
        artist_counts: Dict[str, int],
        apply_artist_penalty: bool,
        user: UserProfile,
        tier: str,
    ) -> List[Tuple[Song, float, str, str]]:
        if n <= 0 or not ranked:
            return []

        remaining = list(ranked)
        picked = []
        for _ in range(min(n, len(remaining))):
            best_idx = 0
            best_adjusted = None
            best_item = None
            for idx, item in enumerate(remaining):
                song, score, explanation = item
                penalty = ARTIST_PENALTY_STEP * artist_counts.get(song.artist, 0)
                adjusted = round(score - penalty, 4) if apply_artist_penalty else score

                if best_adjusted is None or adjusted > best_adjusted:
                    best_idx = idx
                    best_adjusted = adjusted
                    best_item = (song, adjusted, explanation)

            if best_item is None:
                break

            item = remaining.pop(best_idx)
            song, score, explanation = item
            artist = song.artist
            previous_count = artist_counts.get(artist, 0)
            artist_counts[artist] = previous_count + 1

            if apply_artist_penalty:
                penalty = ARTIST_PENALTY_STEP * previous_count
                score = round(score - penalty, 4)
                explanation = self.explain_recommendation(user, song)
                if previous_count > 0:
                    explanation = f"{explanation}\nrepeat-artist penalty ({-penalty:.3f})"

            picked.append((song, score, explanation, tier))

        return picked

    def _select_top_n_with_tier_from_items(
        self,
        ranked: List[Tuple[Song, float, str, str]],
        n: int,
        artist_counts: Dict[str, int],
        apply_artist_penalty: bool,
        user: UserProfile,
    ) -> List[Tuple[Song, float, str, str]]:
        if n <= 0 or not ranked:
            return []

        remaining = list(ranked)
        picked = []
        for _ in range(min(n, len(remaining))):
            best_idx = 0
            best_adjusted = None
            best_item = None
            for idx, item in enumerate(remaining):
                song, score, explanation, tier = item
                penalty = ARTIST_PENALTY_STEP * artist_counts.get(song.artist, 0)
                adjusted = round(score - penalty, 4) if apply_artist_penalty else score

                if best_adjusted is None or adjusted > best_adjusted:
                    best_idx = idx
                    best_adjusted = adjusted
                    best_item = (song, adjusted, explanation, tier)

            if best_item is None:
                break

            item = remaining.pop(best_idx)
            song, score, explanation, tier = item
            artist = song.artist
            previous_count = artist_counts.get(artist, 0)
            artist_counts[artist] = previous_count + 1

            if apply_artist_penalty:
                penalty = ARTIST_PENALTY_STEP * previous_count
                score = round(score - penalty, 4)
                explanation = self.explain_recommendation(user, song)
                if previous_count > 0:
                    explanation = f"{explanation}\nrepeat-artist penalty ({-penalty:.3f})"

            picked.append((song, score, explanation, tier))

        return picked
        