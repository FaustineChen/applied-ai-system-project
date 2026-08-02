import argparse
import logging

from constants import WEIGHTS
from explanation_generator import ExplanationGenerator
from feedback_handler import FeedbackHandler
from gemini_client import GeminiClient
from interaction_log_store import InteractionLogStore
from rag_evidence_finder import RAGEvidenceFinder
from recommender import Recommender, load_songs
from song import Song
from tabulate import tabulate
from user_profile import UserProfile

SONGS = load_songs("data/songs.csv")

logger = logging.getLogger(__name__)


def get_user_profile(history_store: InteractionLogStore) -> UserProfile:
    """Step 1: enter user id, offer to reuse last session's prefs if any exist,
    otherwise collect genre/mood/feature preferences + artist diversity toggle."""
    while True:
        user_id = input("Enter user ID: ").strip()
        if user_id and user_id.lower() != "guest":
            break
        print("User ID is required and cannot be 'guest'. Please enter a real user ID.")

    last_preferences = history_store.get_last_preferences(user_id)
    if last_preferences is not None:
        print("Found previous preferences for this user:")
        print(f"  genre={last_preferences.favorite_genre}")
        print(f"  mood={last_preferences.favorite_mood}")

        reuse_choice = input("Do you want to reuse the previous genre/mood? (yes/no): ").strip().lower()
        if reuse_choice == "yes":
            favorite_genre = last_preferences.favorite_genre
            favorite_mood = last_preferences.favorite_mood
        else:
            favorite_genre = input("Favorite genre (optional): ").strip() or None
            favorite_mood = input("Favorite mood (optional): ").strip() or None
    else:
        favorite_genre = input("Favorite genre (optional): ").strip() or None
        favorite_mood = input("Favorite mood (optional): ").strip() or None

    target_energy = input("Target energy (optional): ").strip()
    target_danceability = input("Target danceability (optional): ").strip()
    likes_acoustic = input("Likes acoustic songs? (yes/no/blank): ").strip().lower()

    return UserProfile(
        user_id=user_id,
        favorite_genre=favorite_genre,
        favorite_mood=favorite_mood,
        target_energy=float(target_energy) if target_energy else None,
        target_danceability=float(target_danceability) if target_danceability else None,
        likes_acoustic=True if likes_acoustic == "yes" else False if likes_acoustic == "no" else None,
    )


def ask_batch_feedback(songs: list[Song]):
    """Prompt: 'Any songs you liked?' / 'Any songs you disliked?' — both
    optional, both can select zero, multiple, or all of the 5 songs shown."""
    print("\nSelect liked songs by number (comma-separated, blank for none):")
    liked_input = input("Liked song numbers: ").strip()
    liked_ids = {int(token) for token in liked_input.split(",") if token.strip()} if liked_input else set()

    print("Select disliked songs by number (comma-separated, blank for none):")
    disliked_input = input("Disliked song numbers: ").strip()
    disliked_ids = {int(token) for token in disliked_input.split(",") if token.strip()} if disliked_input else set()

    liked_songs = [songs[index - 1] for index in sorted(liked_ids) if 1 <= index <= len(songs)]
    disliked_songs = [songs[index - 1] for index in sorted(disliked_ids) if 1 <= index <= len(songs)]
    return liked_songs, disliked_songs


def apply_feedback_and_log(
    user: UserProfile,
    liked_songs: list[Song],
    disliked_songs: list[Song],
    current_weights: dict,
    feedback_handler: FeedbackHandler,
    target: dict,
):
    """Log likes/dislikes and update session weights for dislikes."""
    updated_weights = dict(current_weights)

    for song in liked_songs:
        feedback_handler.log_feedback(user, song.id, "liked", dict(updated_weights))

    for song in disliked_songs:
        updated_weights = feedback_handler.adjust_weight(song, target, updated_weights)
        feedback_handler.log_feedback(user, song.id, "disliked", dict(updated_weights))

    return updated_weights


def run_session(user, weights, history, recommender, explanation_generator, feedback_handler, history_store):
    """Steps 2-4: show a batch of 5 recommendations, let the user mark any
    liked/disliked (none required), log every marked song, then — if any
    dislikes were given — adjust weights (once per disliked song, applied
    in sequence) and regenerate a fresh batch. Ends when a batch produces
    no dislikes (including when nothing was marked at all)."""
    while True:
        logger.debug("current weights: %s", weights)
        # --- 2. Recommendation generation ---
        results = recommender.recommend_with_metadata(user, history, k=5)
        songs = [song for song, _score, _explanation, _tier in results]

        # --- 3. RAG-based explanation ---
        base_explanations = {song.id: base_explanation for song, _score, base_explanation, _tier in results}
        rag_explanations = explanation_generator.generate_for_list(
            songs, user.user_id, base_explanations=base_explanations
        )

        table_rows = []
        for index, (song, score, base_explanation, tier) in enumerate(results, start=1):
            explanation_parts = [line.strip() for line in base_explanation.split("\n") if line.strip()]
            rag_text = rag_explanations.get(song.id, "")
            if rag_text:
                explanation_parts.extend([line.strip() for line in rag_text.split("\n") if line.strip()])
            if not explanation_parts:
                explanation_parts = ["No explanation available"]

            explanation_cell = "\n".join(explanation_parts)
            table_rows.append([index, song.title, song.artist, tier, f"{score:.2f}", explanation_cell])

        print(tabulate(table_rows, headers=["#", "Title", "Artist", "Tier", "Score", "Explanation"], tablefmt="grid", maxcolwidths=[3, 12, 12, 8, 6, 36]))

        # --- collect batch feedback: which songs (if any) liked/disliked ---
        liked_songs, disliked_songs = ask_batch_feedback(songs)

        target = recommender.compute_target(user)
        weights = apply_feedback_and_log(
            user=user,
            liked_songs=liked_songs,
            disliked_songs=disliked_songs,
            current_weights=weights,
            feedback_handler=feedback_handler,
            target=target,
        )

        if not disliked_songs:
            break  # nothing disliked this round (or nothing marked at all) -> done

        # re-fetch history so this round's songs are excluded from the next batch
        history = history_store.get_history_by_user(user.user_id)


def parse_args():
    parser = argparse.ArgumentParser(description="VibeFinder 2.0 CLI")
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Show internal diagnostics (session weights each round, LLM call outcomes). "
        "Off by default for a clean user-facing demo.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="[%(name)s] %(message)s",
    )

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