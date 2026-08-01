from typing import Dict

# Default weight given to each feature when scoring a song against the target.
WEIGHTS: Dict[str, float] = {
    "energy": 0.3,
    "danceability": 0.3,
    "acousticness": 0.3,
    "valence": 0.1,
}

# Maps a mood label to a target valence value, used when the user provides
# favorite_mood instead of (or alongside) explicit feature targets.
MOOD_TO_VALENCE: Dict[str, float] = {
    "happy": 0.85,
    "euphoric": 0.90,
    "confident": 0.70,
    "relaxed": 0.70,
    "peaceful": 0.75,
    "chill": 0.65,
    "focused": 0.55,
    "nostalgic": 0.55,
    "intense": 0.45,
    "moody": 0.35,
    "angry": 0.20,
}
# neutral fallback for an unrecognized mood label
DEFAULT_VALENCE_TARGET = 0.5

# ~20% explore / 80% exploit, standard epsilon-greedy range
EXPLORE_RATIO = 0.2

# below this, small requests favor precision over discovery
MIN_N_FOR_EXPLORE = 3

# deducted per prior occurrence of the same artist, cumulative

ARTIST_PENALTY_STEP = 0.015

# How much a single dislike lowers the least-discriminating feature's weight.
# Weights are floored at 0 (see FeedbackHandler.adjust_weight) and never go negative.
ADJUSTMENT_STEP = 0.1