from interaction_log import InteractionLog
from interaction_log_store import InteractionLogStore
from rag_evidence_finder import RAGEvidenceFinder
from song import Song


def test_find_evidence_prefers_genre_matches(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        2: Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25),
        3: Song(3, "Song C", "Artist C", "rock", "intense", 0.9, 140, 0.3, 0.6, 0.1),
    }
    finder = RAGEvidenceFinder(store, song_lookup)

    store.save_interaction(
        InteractionLog(
            user_id="u1",
            song_id=2,
            feedback="liked",
            timestamp=None,  # type: ignore[arg-type]
            weights_used={},
            mood_used="happy",
            genre_used="pop",
        )
    )
    store.save_interaction(
        InteractionLog(
            user_id="u1",
            song_id=3,
            feedback="liked",
            timestamp=None,  # type: ignore[arg-type]
            weights_used={},
            mood_used="intense",
            genre_used="rock",
        )
    )

    evidence = finder.find_evidence(song_lookup[1], "u1")

    assert len(evidence) >= 1
    assert evidence[0].id == 2


def test_feature_distance_is_zero_for_identical_songs() -> None:
    song_a = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.7, 0.6, 0.2)
    song_b = Song(2, "Song B", "Artist B", "pop", "happy", 0.8, 120, 0.7, 0.6, 0.2)

    assert RAGEvidenceFinder(InteractionLogStore(file_path="/tmp/unused.json"), {}).feature_distance(song_a, song_b) == 0.0


def test_feature_distance_sums_absolute_differences() -> None:
    song_a = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.7, 0.6, 0.2)
    song_b = Song(2, "Song B", "Artist B", "pop", "happy", 0.2, 80, 0.1, 0.1, 0.8)

    distance = RAGEvidenceFinder(InteractionLogStore(file_path="/tmp/unused.json"), {}).feature_distance(song_a, song_b)

    assert distance == 0.6 + 0.5 + 0.6 + 0.6


def test_find_evidence_ranks_same_genre_matches_before_other_genres(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        2: Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25),
        3: Song(3, "Song C", "Artist C", "pop", "happy", 0.6, 100, 0.70, 0.70, 0.3),
        4: Song(4, "Song D", "Artist D", "rock", "intense", 0.9, 140, 0.3, 0.6, 0.1),
    }
    finder = RAGEvidenceFinder(store, song_lookup)

    for song_id in [2, 3, 4]:
        store.save_interaction(
            InteractionLog(
                user_id="u1",
                song_id=song_id,
                feedback="liked",
                timestamp=None,
                weights_used={},
                mood_used="happy",
                genre_used="pop" if song_id != 4 else "rock",
            )
        )

    evidence = finder.find_evidence(song_lookup[1], "u1")

    assert len(evidence) == 2
    assert all(candidate.genre == "pop" for candidate in evidence)
    assert [candidate.id for candidate in evidence] == [2, 3]


def test_find_evidence_returns_one_same_genre_and_one_other_when_only_one_same_genre_exists(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        2: Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25),
        3: Song(3, "Song C", "Artist C", "rock", "intense", 0.9, 140, 0.3, 0.6, 0.1),
    }
    finder = RAGEvidenceFinder(store, song_lookup)

    store.save_interaction(
        InteractionLog(user_id="u1", song_id=2, feedback="liked", timestamp=None, weights_used={}, mood_used="happy", genre_used="pop")
    )
    store.save_interaction(
        InteractionLog(user_id="u1", song_id=3, feedback="liked", timestamp=None, weights_used={}, mood_used="intense", genre_used="rock")
    )

    evidence = finder.find_evidence(song_lookup[1], "u1")

    assert evidence[0].id == 2
    assert evidence[1].genre == "rock"


def test_find_evidence_falls_back_to_all_liked_songs_when_no_same_genre_matches_exist(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        2: Song(2, "Song B", "Artist B", "rock", "intense", 0.6, 100, 0.4, 0.5, 0.3),
        3: Song(3, "Song C", "Artist C", "jazz", "calm", 0.7, 110, 0.5, 0.6, 0.4),
    }
    finder = RAGEvidenceFinder(store, song_lookup)

    store.save_interaction(
        InteractionLog(user_id="u1", song_id=2, feedback="liked", timestamp=None, weights_used={}, mood_used="intense", genre_used="rock")
    )
    store.save_interaction(
        InteractionLog(user_id="u1", song_id=3, feedback="liked", timestamp=None, weights_used={}, mood_used="calm", genre_used="jazz")
    )

    evidence = finder.find_evidence(song_lookup[1], "u1")

    assert [candidate.id for candidate in evidence] == [3, 2]


def test_find_evidence_returns_empty_list_when_no_liked_songs_exist() -> None:
    store = InteractionLogStore(file_path="/tmp/unused.json")
    song_lookup = {1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)}
    finder = RAGEvidenceFinder(store, song_lookup)

    assert finder.find_evidence(song_lookup[1], "u1") == []
