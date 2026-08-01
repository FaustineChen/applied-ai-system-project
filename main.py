from constants import WEIGHTS
from explanation_generator import ExplanationGenerator
from feedback_handler import FeedbackHandler
from gemini_client import GeminiClient
from interaction_log_store import InteractionLogStore
from rag_evidence_finder import RAGEvidenceFinder
from recommender import Recommender
from user_profile import UserProfile

# TODO: load your song dataset into a List[Song] here
SONGS = []


def get_user_profile(history_store: InteractionLogStore) -> UserProfile:
    """Step 1: enter user id, offer to reuse last session's prefs if any exist,
    otherwise collect genre/mood/feature preferences + artist diversity toggle."""
    ...


def ask_batch_feedback(songs):
    """Prompt: 'Any songs you liked?' / 'Any songs you disliked?' — both
    optional, both can select zero, multiple, or all of the 5 songs shown."""
    ...


def run_session(user, weights, history, recommender, explanation_generator, feedback_handler, history_store):
    """Steps 2-4: show a batch of 5 recommendations, let the user mark any
    liked/disliked (none required), log every marked song, then — if any
    dislikes were given — adjust weights (once per disliked song, applied
    in sequence) and regenerate a fresh batch. Ends when a batch produces
    no dislikes (including when nothing was marked at all)."""
    while True:
        # --- 2. Recommendation generation ---
        results = recommender.recommend(user, history, k=5)
        songs = [song for song, _score, _explanation in results]

        # --- 3. RAG-based explanation ---
        rag_explanations = explanation_generator.generate_for_list(songs, user.user_id)

        for song, score, base_explanation in results:
            full_explanation = base_explanation + rag_explanations.get(song.id, "")
            print(f"{song.title} by {song.artist} — {full_explanation}")

        # --- collect batch feedback: which songs (if any) liked/disliked ---
        liked_songs, disliked_songs = ask_batch_feedback(songs)

        for song in liked_songs:
            feedback_handler.log_feedback(user, song.id, "liked", weights)
        for song in disliked_songs:
            feedback_handler.log_feedback(user, song.id, "disliked", weights)

        if not disliked_songs:
            break  # nothing disliked this round (or nothing marked at all) -> done

        # --- adjust weights once per disliked song, applied in sequence ---
        target = recommender.compute_target(user)
        for song in disliked_songs:
            weights = feedback_handler.adjust_weight(song, target, weights)

        # re-fetch history so this round's songs are excluded from the next batch
        history = history_store.get_history_by_user(user.user_id)


def main():
    # --- wiring: build each class once, share instances where needed ---
    history_store = InteractionLogStore()
    recommender = Recommender(SONGS)
    song_lookup = recommender._by_id
    evidence_finder = RAGEvidenceFinder(history_store, song_lookup)
    llm_client = GeminiClient()
    explanation_generator = ExplanationGenerator(evidence_finder, llm_client)
    feedback_handler = FeedbackHandler(history_store)

    # --- 1. User entry ---
    user = get_user_profile(history_store)  # prompts for id, shows/reuses last prefs

    # --- session-scoped state ---
    weights = dict(WEIGHTS)
    history = history_store.get_history_by_user(user.user_id)

    run_session(
        user, weights, history,
        recommender, explanation_generator, feedback_handler, history_store,
    )

if __name__ == "__main__":
    main()