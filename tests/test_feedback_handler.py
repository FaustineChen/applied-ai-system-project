from datetime import datetime

from feedback_handler import FeedbackHandler
from interaction_log import InteractionLog
from interaction_log_store import InteractionLogStore
from main import apply_feedback_and_log
from song import Song
from user_profile import UserProfile


def test_adjust_weight_reduces_smallest_gap_feature(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    handler = FeedbackHandler(store)
    user = UserProfile(user_id="u1", favorite_genre="pop", favorite_mood="happy")

    handler.log_feedback(user, 1, "liked", {"energy": 0.3, "danceability": 0.3, "acousticness": 0.3, "valence": 0.1})

    updated = handler.adjust_weight(
        disliked_song=1,
        target={"energy": 0.8, "danceability": 0.8},
        current_weights={"energy": 0.3, "danceability": 0.3, "acousticness": 0.3, "valence": 0.1},
    )

    assert updated["energy"] < 0.3
    assert updated["danceability"] < 0.3


def test_adjust_weight_splits_step_evenly_on_tie() -> None:
    handler = FeedbackHandler(InteractionLogStore(file_path="/tmp/unused.json"))
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.5, 120, 0.5, 0.75, 0.2)
    current_weights = {"energy": 0.4, "danceability": 0.4, "acousticness": 0.4}

    updated = handler.adjust_weight(
        song,
        {"energy": 0.75, "danceability": 0.5, "acousticness": 0.9},
        current_weights,
    )

    assert updated["energy"] == 0.35
    assert updated["danceability"] == 0.35
    assert updated["acousticness"] == 0.4


def test_adjust_weight_leaves_weights_unchanged_for_empty_target() -> None:
    handler = FeedbackHandler(InteractionLogStore(file_path="/tmp/unused.json"))
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    current_weights = {"energy": 0.3, "danceability": 0.2, "acousticness": 0.1, "valence": 0.4}

    updated = handler.adjust_weight(song, {}, current_weights)

    assert updated == current_weights


def test_adjust_weight_reduces_the_smallest_gap_not_the_largest_gap() -> None:
    handler = FeedbackHandler(InteractionLogStore(file_path="/tmp/unused.json"))
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.9, 120, 0.1, 0.2, 0.1)
    current_weights = {"energy": 0.4, "danceability": 0.4, "acousticness": 0.4, "valence": 0.4}

    updated = handler.adjust_weight(song, {"energy": 0.8, "danceability": 0.2, "acousticness": 0.3, "valence": 0.9}, current_weights)

    assert updated["danceability"] < 0.4
    assert updated["energy"] == 0.4
    assert updated["acousticness"] == 0.4
    assert updated["valence"] == 0.4


def test_adjust_weight_never_goes_negative_after_reaching_zero() -> None:
    handler = FeedbackHandler(InteractionLogStore(file_path="/tmp/unused.json"))
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.9, 120, 0.1, 0.2, 0.1)
    current_weights = {"energy": 0.1, "danceability": 0.1}

    first = handler.adjust_weight(song, {"energy": 0.8}, current_weights)
    second = handler.adjust_weight(song, {"energy": 0.8}, first)

    assert first["energy"] == 0.0
    assert second["energy"] == 0.0


def test_adjust_weight_accumulates_multiple_dislikes_for_same_and_different_features() -> None:
    handler = FeedbackHandler(InteractionLogStore(file_path="/tmp/unused.json"))
    song_a = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    song_b = Song(2, "Song B", "Artist B", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    song_c = Song(3, "Song C", "Artist C", "pop", "happy", 0.2, 120, 0.2, 0.2, 0.2)
    current_weights = {"energy": 0.3, "danceability": 0.3, "acousticness": 0.3, "valence": 0.1}

    after_a = handler.adjust_weight(song_a, {"energy": 0.9}, current_weights)
    after_b = handler.adjust_weight(song_b, {"energy": 0.9}, after_a)
    after_c = handler.adjust_weight(song_c, {"valence": 0.9}, after_b)

    assert after_a["energy"] == 0.2
    assert after_b["energy"] == 0.1
    assert after_c["energy"] == 0.1
    assert after_c["valence"] == 0.0


def test_apply_feedback_and_log_uses_updated_weights_for_dislikes(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    handler = FeedbackHandler(store)
    user = UserProfile(user_id="u1", favorite_genre="pop", favorite_mood="happy")
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    initial_weights = {"energy": 0.3, "danceability": 0.3, "acousticness": 0.3, "valence": 0.1}

    updated_weights = apply_feedback_and_log(
        user=user,
        liked_songs=[],
        disliked_songs=[song],
        current_weights=initial_weights,
        feedback_handler=handler,
        target={"energy": 0.8, "danceability": 0.8},
    )

    logs = store.get_history_by_user(user.user_id)
    assert len(logs) == 1
    assert logs[0].feedback == "disliked"
    assert logs[0].weights_used["energy"] < initial_weights["energy"]
    assert logs[0].weights_used == updated_weights
