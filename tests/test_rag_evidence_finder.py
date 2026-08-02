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
