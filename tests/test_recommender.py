from pathlib import Path

from constants import DEFAULT_VALENCE_TARGET, MOOD_TO_VALENCE
from interaction_log import InteractionLog
from recommender import Recommender, load_songs
from song import Song
from user_profile import UserProfile


def test_load_songs_reads_csv(tmp_path: Path) -> None:
    csv_path = tmp_path / "songs.csv"
    csv_path.write_text(
        "id,title,artist,genre,mood,energy,tempo_bpm,valence,danceability,acousticness\n"
        "1,Song A,Artist A,pop,happy,0.8,120,0.8,0.8,0.2\n",
        encoding="utf-8",
    )

    songs = load_songs(str(csv_path))

    assert len(songs) == 1
    assert songs[0].title == "Song A"
    assert songs[0].artist == "Artist A"


def test_recommend_returns_results_for_simple_profile() -> None:
    songs = [
        Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        Song(2, "Song B", "Artist B", "rock", "intense", 0.9, 140, 0.3, 0.6, 0.1),
    ]
    user = UserProfile(
        user_id="user-1",
        favorite_genre="pop",
        favorite_mood="happy",
        target_energy=0.8,
        target_danceability=0.8,
        likes_acoustic=False,
    )

    recommender = Recommender(songs)
    results = recommender.recommend(user, [], k=1)

    assert len(results) == 1
    assert results[0][0].id == 1


def test_recommend_with_metadata_returns_tier() -> None:
    songs = [
        Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        Song(2, "Song B", "Artist B", "rock", "intense", 0.9, 140, 0.3, 0.6, 0.1),
    ]
    user = UserProfile(
        user_id="user-1",
        favorite_genre="pop",
        favorite_mood="happy",
        target_energy=0.8,
        target_danceability=0.8,
        likes_acoustic=False,
    )

    recommender = Recommender(songs)
    results = recommender.recommend_with_metadata(user, [], k=1)

    assert len(results) == 1
    assert results[0][0].id == 1
    assert results[0][3] == "Exploit"


def test_recommend_with_metadata_adds_penalty_reason_for_repeat_artist() -> None:
    songs = [
        Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        Song(2, "Song B", "Artist A", "pop", "happy", 0.7, 100, 0.7, 0.7, 0.2),
        Song(3, "Song C", "Artist B", "pop", "happy", 0.6, 110, 0.6, 0.6, 0.2),
    ]
    user = UserProfile(
        user_id="user-1",
        favorite_genre="pop",
        favorite_mood="happy",
        target_energy=0.8,
        target_danceability=0.8,
        likes_acoustic=False,
    )

    recommender = Recommender(songs)
    ranked = [
        (songs[0], 0.9, "energy match (0.90)"),
        (songs[1], 0.8, "energy match (0.80)"),
        (songs[2], 0.7, "energy match (0.70)"),
    ]
    picked = recommender._select_top_n_with_tier(ranked, 2, {}, True, user, "Exploit")

    assert len(picked) == 2
    assert "repeat-artist penalty" in picked[1][2]


def test_compute_target_returns_empty_dict_when_nothing_is_specified() -> None:
    recommender = Recommender([])
    user = UserProfile(user_id="u1")

    assert recommender.compute_target(user) == {}


def test_compute_target_only_includes_specified_energy() -> None:
    recommender = Recommender([])
    user = UserProfile(user_id="u1", target_energy=0.75)

    target = recommender.compute_target(user)

    assert target == {"energy": 0.75}


def test_compute_target_maps_favorite_mood_to_valence() -> None:
    recommender = Recommender([])
    user = UserProfile(user_id="u1", favorite_mood="happy")

    target = recommender.compute_target(user)

    assert target["valence"] == MOOD_TO_VALENCE["happy"]


def test_compute_target_falls_back_to_default_valence_for_unknown_mood() -> None:
    recommender = Recommender([])
    user = UserProfile(user_id="u1", favorite_mood="mystery-mood")

    target = recommender.compute_target(user)

    assert target["valence"] == DEFAULT_VALENCE_TARGET


def test_compute_target_sets_acousticness_from_likes_acoustic() -> None:
    recommender = Recommender([])
    user_true = UserProfile(user_id="u1", likes_acoustic=True)
    user_false = UserProfile(user_id="u1", likes_acoustic=False)

    assert recommender.compute_target(user_true)["acousticness"] == 1.0
    assert recommender.compute_target(user_false)["acousticness"] == 0.0


def test_compute_target_includes_all_four_features_when_all_preferences_are_present() -> None:
    recommender = Recommender([])
    user = UserProfile(
        user_id="u1",
        target_energy=0.8,
        target_danceability=0.7,
        likes_acoustic=True,
        favorite_mood="relaxed",
    )

    target = recommender.compute_target(user)

    assert set(target) == {"energy", "danceability", "acousticness", "valence"}
    assert target["energy"] == 0.8
    assert target["danceability"] == 0.7
    assert target["acousticness"] == 1.0
    assert target["valence"] == MOOD_TO_VALENCE["relaxed"]


def test_score_song_returns_zero_and_no_reasons_for_empty_target() -> None:
    recommender = Recommender([])
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    user = UserProfile(user_id="u1")

    score, reasons = recommender.score_song(user, song)

    assert score == 0.0
    assert reasons == []


def test_score_song_uses_only_the_active_feature_when_other_features_are_not_targeted() -> None:
    recommender = Recommender([])
    song_a = Song(1, "Song A", "Artist A", "pop", "happy", 0.3, 120, 0.8, 0.2, 0.2)
    song_b = Song(2, "Song B", "Artist B", "pop", "happy", 0.3, 130, 0.1, 0.9, 0.9)
    user = UserProfile(user_id="u1", target_energy=0.8)

    score_a, _ = recommender.score_song(user, song_a)
    score_b, _ = recommender.score_song(user, song_b)

    assert score_a == score_b


def test_score_song_matches_the_manual_weighted_formula() -> None:
    recommender = Recommender([])
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.3, 120, 0.8, 0.2, 0.2)
    user = UserProfile(user_id="u1", target_energy=0.8)
    weights = {"energy": 0.6, "danceability": 0.0, "acousticness": 0.0, "valence": 0.0}

    score, reasons = recommender.score_song(user, song, weights=weights)

    expected = 0.6 * (1 - abs(0.8 - 0.3))
    assert score == round(expected, 4)
    assert reasons == ["energy match (0.50)"]


def test_recommend_songs_returns_exactly_k_candidates_when_pool_is_large() -> None:
    songs = [
        Song(i, f"Song {i}", f"Artist {i}", "pop", "happy", 0.5 + i * 0.01, 100 + i, 0.5, 0.5, 0.2)
        for i in range(1, 8)
    ]
    recommender = Recommender(songs)
    user = UserProfile(user_id="u1", favorite_genre="pop", favorite_mood="happy")

    results = recommender.recommend_songs(user, [], k=3)

    assert len(results) == 3


def test_recommend_songs_excludes_already_rated_songs() -> None:
    songs = [
        Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.7, 0.7, 0.3),
        Song(3, "Song C", "Artist C", "rock", "intense", 0.6, 130, 0.4, 0.6, 0.4),
    ]
    recommender = Recommender(songs)
    user = UserProfile(user_id="u1", favorite_genre="pop", favorite_mood="happy")
    history = [
        InteractionLog(
            user_id="u1",
            song_id=2,
            feedback="liked",
            timestamp=None,
            weights_used={},
            mood_used="happy",
            genre_used="pop",
        )
    ]

    results = recommender.recommend_songs(user, history, k=2)

    assert all(result[0].id != 2 for result in results)


def test_recommend_songs_falls_back_to_feature_similarity_for_small_filtered_pool() -> None:
    songs = [
        Song(1, "Song A", "Artist A", "jazz", "sad", 0.3, 90, 0.4, 0.5, 0.2),
        Song(2, "Song B", "Artist B", "jazz", "calm", 0.4, 95, 0.5, 0.4, 0.3),
        Song(3, "Song C", "Artist C", "pop", "sad", 0.5, 100, 0.6, 0.6, 0.4),
        Song(4, "Song D", "Artist D", "rock", "energetic", 0.6, 110, 0.7, 0.7, 0.5),
        Song(5, "Song E", "Artist E", "classical", "dreamy", 0.7, 115, 0.8, 0.8, 0.6),
    ]
    recommender = Recommender(songs)
    user = UserProfile(user_id="u1", favorite_genre="jazz", favorite_mood="sad")

    results = recommender.recommend_songs(user, [], k=3)

    assert len(results) == 3
    assert any(result[0].genre != "jazz" or result[0].mood != "sad" for result in results)
