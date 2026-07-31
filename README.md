# VibeFinder Extension — Implementation Spec

## How The System Works
### 1. User Entry

- User enters a user ID.
- If history exists: show last session's genre, mood, and feature preferences for reference.
- Returning user: choose whether to reuse genre/mood.
  - Reuse → skip to feature preferences (still optional to reuse).
  - Don't reuse → re-enter everything, same as a new user.
- New user: enters preferences directly.
- All preference fields (genre, mood, feature targets) are **optional** for everyone.
- Artist diversity toggle (optional) is asked regardless of new/returning status.

### 2. Recommendation Generation

1. Exclude songs the user has already heard/rated in recent history (filter out before ranking).
2. Rank candidates:
   - 80% exploit (best match to target/weights)
   - 20% explore (broadened criteria for diversity)
   - If pool is still too small: fallback to pure feature-similarity ranking
3. Output per song: `Title, Artist, Tier, Score, Explanation`

### 3. RAG-Based Explanation

For **each** recommended song independently:

1. Query the user's liked-song history for this song's **genre**.
   - If ≥2 genre matches → rank them by feature distance (energy/danceability/acousticness/valence) to this song, take top 2.
   - If exactly 1 genre match → that one is evidence #1; evidence #2 is the closest feature-similarity match from the rest of history (any genre).
   - If 0 genre matches → skip genre step entirely, rank **all** liked history by feature distance, take top 2.
2. Each song ends up with an ordered evidence list (best → 2nd best).

**Deduplication across the list** (process songs in order):
- Take the top evidence song. If it hasn't been used yet in this recommendation batch → use it, mark as used.
- If it's already used → try the 2nd-best evidence.
- If the 2nd-best is also already used → no evidence attached; explanation falls back to numeric-only (no historical reference).

**Explanation text**:
- Always includes the numeric feature explanation (baseline, unchanged from existing system).
- If evidence exists, append one sentence referencing it:
  - Genre match: *"...and shares the same hip-hop style as [Song A], which you liked before."*
  - Feature match: *"...its energy and danceability are close to [Song B] (pop), which you liked before."*
- LLM only writes the sentence from the evidence data provided — it must not invent songs or genres not in that data. Guardrail validates the generated sentence references only the provided evidence.

### 4. User Feedback (per song)

- **Liked** → save log entry, weights unchanged.
- **Disliked** → save log entry, then adjust weights and re-rank immediately.

**Weight adjustment rule (on dislike)**:
- Compare the rejected song's features to the target values.
- Find the feature with the **smallest gap** (i.e., it matched the target but the user still disliked the song).
- Lower that feature's weight — the reasoning: since it matched but didn't drive satisfaction, it's likely not something this user actually cares about.

**Log entry fields**: `user_id, song_id, mood/genre preference used this session, feedback, timestamp, weights_used`

### 5. Scope Rules

- Weight adjustments are **session-scoped only** — always reset to default weights at the start of a new session, regardless of reused mood/genre.
- Liked/disliked history **never** affects ranking scores directly — it is only used for RAG evidence in explanations.



- Each `Song` stores the following attributes:
  - `title`, `artist` — identification/display only, not used in scoring
  - `genre` — categorical, used as a hard filter
  - `mood` — categorical, used as a hard filter
  - `energy`, `valence`, `danceability`, `acousticness` — continuous numeric features (0–1 range), used for similarity ranking
- The `UserProfile` stores a subset of the Song attributes — only the ones relevant to personalization, not metadata like title/artist. All fields are optional (can be None), since a user is not required to fill in every preference:
  - `favorite_genre` (str, optional)
  - `favorite_mood` (str, optional)
  - `target_energy` (float, optional)
  - `target_danceability` (float, optional)
  - `likes_acoustic` (bool, optional)


