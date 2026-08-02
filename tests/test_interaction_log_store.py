from datetime import datetime

from interaction_log import InteractionLog
from interaction_log_store import InteractionLogStore
from user_profile import UserProfile


def test_interaction_log_store_persists_and_reads(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))

    log = InteractionLog(
        user_id="user-1",
        song_id=7,
        feedback="liked",
        timestamp=datetime(2024, 1, 1, 12, 0, 0),
        weights_used={"energy": 0.3, "danceability": 0.3},
        mood_used="happy",
        genre_used="pop",
    )

    store.save_interaction(log)

    history = store.get_history_by_user("user-1")
    liked = store.get_liked_by_user("user-1")
    last_preferences = store.get_last_preferences("user-1")

    assert len(history) == 1
    assert len(liked) == 1
    assert history[0].song_id == 7
    assert isinstance(last_preferences, UserProfile)
    assert last_preferences.user_id == "user-1"
    assert last_preferences.favorite_genre == "pop"
    assert last_preferences.favorite_mood == "happy"
