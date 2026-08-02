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
    assert updated["danceability"] == 0.3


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
