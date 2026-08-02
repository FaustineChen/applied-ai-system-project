from rag_evidence_finder import RAGEvidenceFinder
from explanation_generator import ExplanationGenerator
from interaction_log import InteractionLog
from interaction_log_store import InteractionLogStore
from song import Song


def test_generate_for_list_uses_evidence_when_available(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        2: Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25),
        3: Song(3, "Song C", "Artist C", "rock", "intense", 0.9, 140, 0.3, 0.6, 0.1),
    }
    store.save_interaction(
        InteractionLog(
            user_id="u1", song_id=2, feedback="liked", timestamp=None,
            weights_used={}, mood_used="happy", genre_used="pop",
        )
    )
    evidence_finder = RAGEvidenceFinder(store, song_lookup)

    class StubLLM:
        def __init__(self) -> None:
            self.calls = []

        def generate_explanation(self, song, evidence, base_explanation=None):
            self.calls.append((song.title, evidence.title if evidence else None, base_explanation))
            return f"llm explanation for {song.title}"

    llm = StubLLM()
    generator = ExplanationGenerator(evidence_finder, llm)

    explanations = generator.generate_for_list([song_lookup[1]], "u1", {1: "energy match (0.90)"})

    assert 1 in explanations
    assert explanations[1] == "llm explanation for Song A"
    assert llm.calls[0][1] == "Song B"
    assert llm.calls[0][2] == "energy match (0.90)"


def test_generate_for_list_uses_llm_output_when_available(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        2: Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25),
    }
    store.save_interaction(
        InteractionLog(
            user_id="u1", song_id=2, feedback="liked", timestamp=None,
            weights_used={}, mood_used="happy", genre_used="pop",
        )
    )
    evidence_finder = RAGEvidenceFinder(store, song_lookup)

    class StubLLM:
        def generate_explanation(self, song, evidence, base_explanation=None):
            return f"llm explanation for {song.title}"

    generator = ExplanationGenerator(evidence_finder, StubLLM())

    explanations = generator.generate_for_list([song_lookup[1]], "u1")

    assert explanations[1] == "llm explanation for Song A"


def test_generate_for_list_skips_llm_when_no_evidence_available(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
    }
    evidence_finder = RAGEvidenceFinder(store, song_lookup)

    class StubLLM:
        def __init__(self) -> None:
            self.called = False

        def generate_explanation(self, song, evidence, base_explanation=None):
            self.called = True
            return f"llm explanation for {song.title}"

    llm = StubLLM()
    generator = ExplanationGenerator(evidence_finder, llm)

    explanations = generator.generate_for_list([song_lookup[1]], "u1")

    assert explanations[1] == "no additional history evidence available."
    assert llm.called is False


def test_select_evidence_uses_second_best_when_first_best_is_already_used(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        2: Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25),
        3: Song(3, "Song C", "Artist C", "pop", "happy", 0.6, 100, 0.70, 0.70, 0.3),
    }
    for song_id in [2, 3]:
        store.save_interaction(
            InteractionLog(
                user_id="u1", song_id=song_id, feedback="liked", timestamp=None,
                weights_used={}, mood_used="happy", genre_used="pop",
            )
        )
    evidence_finder = RAGEvidenceFinder(store, song_lookup)
    generator = ExplanationGenerator(evidence_finder, None)

    selected = generator._select_evidence(song_lookup[1], "u1", {2})

    assert selected is not None
    assert selected.id == 3


def test_select_evidence_returns_none_when_second_best_is_also_used(tmp_path) -> None:
    store = InteractionLogStore(file_path=str(tmp_path / "logs.json"))
    song_lookup = {
        1: Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2),
        2: Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25),
        3: Song(3, "Song C", "Artist C", "pop", "happy", 0.6, 100, 0.70, 0.70, 0.3),
    }
    for song_id in [2, 3]:
        store.save_interaction(
            InteractionLog(
                user_id="u1", song_id=song_id, feedback="liked", timestamp=None,
                weights_used={}, mood_used="happy", genre_used="pop",
            )
        )
    evidence_finder = RAGEvidenceFinder(store, song_lookup)
    generator = ExplanationGenerator(evidence_finder, None)

    selected = generator._select_evidence(song_lookup[1], "u1", {2, 3})

    assert selected is None
