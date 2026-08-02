from unittest.mock import MagicMock

from gemini_client import GeminiClient
from song import Song


def _make_client(has_llm: bool, mock_models_client=None) -> GeminiClient:
    client = GeminiClient.__new__(GeminiClient)
    client.has_llm = has_llm
    client.client = mock_models_client
    return client


def test_generate_explanation_returns_fallback_text_when_llm_unavailable() -> None:
    client = _make_client(has_llm=False, mock_models_client=None)
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    evidence = Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25)

    explanation = client.generate_explanation(song, evidence)

    assert "Song B" in explanation
    assert "no additional history evidence available." not in explanation


def test_generate_explanation_falls_back_when_llm_call_raises() -> None:
    mock_models_client = MagicMock()
    mock_models_client.models.generate_content.side_effect = RuntimeError("429 RESOURCE_EXHAUSTED")
    client = _make_client(has_llm=True, mock_models_client=mock_models_client)
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    evidence = Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25)

    explanation = client.generate_explanation(song, evidence)

    assert "Song B" in explanation
    mock_models_client.models.generate_content.assert_called_once()


def test_generate_explanation_falls_back_when_response_has_no_text() -> None:
    mock_response = MagicMock()
    mock_response.text = None
    mock_models_client = MagicMock()
    mock_models_client.models.generate_content.return_value = mock_response
    client = _make_client(has_llm=True, mock_models_client=mock_models_client)
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    evidence = Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25)

    explanation = client.generate_explanation(song, evidence)

    assert "Song B" in explanation


def test_generate_explanation_uses_llm_response_when_call_succeeds() -> None:
    mock_response = MagicMock()
    mock_response.text = "  This matches your energetic pop taste.  "
    mock_models_client = MagicMock()
    mock_models_client.models.generate_content.return_value = mock_response
    client = _make_client(has_llm=True, mock_models_client=mock_models_client)
    song = Song(1, "Song A", "Artist A", "pop", "happy", 0.8, 120, 0.8, 0.8, 0.2)
    evidence = Song(2, "Song B", "Artist B", "pop", "happy", 0.7, 110, 0.75, 0.75, 0.25)

    explanation = client.generate_explanation(song, evidence)

    assert explanation == "This matches your energetic pop taste."
