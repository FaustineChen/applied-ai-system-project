from pathlib import Path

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
