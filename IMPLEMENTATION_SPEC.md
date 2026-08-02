# How The System Works

## Data model

- Each `Song` stores the following attributes:
  - `title`, `artist` — identification/display only, not used in scoring
  - `genre` — categorical, used as a hard filter
  - `mood` — categorical, used as a hard filter
  - `energy`, `valence`, `danceability`, `acousticness` — continuous numeric features (0–1 range), used for similarity ranking
- The `UserProfile` stores a subset of the `Song` attributes — only the ones relevant to personalization, not metadata like title/artist. All fields are optional (can be `None`), since a user is not required to fill in every preference:
  - `favorite_genre` (str, optional)
  - `favorite_mood` (str, optional)
  - `target_energy` (float, optional)
  - `target_danceability` (float, optional)
  - `likes_acoustic` (bool, optional)

  **Note**: there is no explicit `target_valence` field. Valence is derived from `favorite_mood` rather than stored directly, since valence and mood both describe emotional pleasantness and would otherwise duplicate the same signal.

## 1. User entry

- User enters a user ID.
- If history exists: show last session's genre, mood, and feature preferences for reference.
- Returning user: choose whether to reuse genre/mood.
  - Reuse → skip to feature preferences (still optional to reuse).
  - Don't reuse → re-enter everything, same as a new user.
- New user: enters preferences directly.
- All preference fields (genre, mood, feature targets) are **optional** for everyone.
- Artist diversity toggle (optional) is asked regardless of new/returning status.

## 2. Recommendation generation

The recommender uses a two-stage filter → rank pipeline, split into an exploit and an explore component to balance accuracy with diversity (avoiding filter bubbles).

**Step 0 — Exclude history**
Songs the user has already heard/rated in recent history are removed from the candidate pool before filtering begins.

**Stage 1 — Filter (categorical, hard match)**

| Tier | Genre | Mood | Share of results |
|------|-------|------|-------------------|
| Exploit | must match `favorite_genre` (if provided) | must match `favorite_mood` (if provided) | ~80% |
| Explore — Strategy A | must match | must **differ** | ~20% combined |
| Explore — Strategy B | must **differ** | must match | |

Strategy A and B candidates are pooled together for explore rather than each being assigned a fixed sub-quota.

**Stage 2 — Rank (numeric similarity)**
Both exploit and explore candidates are scored with the *same* weighted distance function — only the Stage 1 filter condition differs between them, since genre/mood are categorical filters, not scored dimensions:

| Dimension | Source of target value | Scoring method |
| --------- | ---------------------- | -------------- |
| `energy` | user's `target_energy` if provided | `1 - abs(target - song.energy)` |
| `valence` | derived from `favorite_mood` (if mood was provided) | `1 - abs(target - song.valence)` |
| `danceability` | user's `target_danceability` if provided | `1 - abs(target - song.danceability)` |
| `acousticness` | user's `likes_acoustic` (boolean) | `song.acousticness` if True, else `1 - song.acousticness` |

Each dimension has a weight. If the user didn't provide a preference for a dimension, its weight is set to 0, so it doesn't affect the final score.

```
final_score = w_energy * energy_score
            + w_valence * valence_score
            + w_danceability * danceability_score
            + w_acousticness * acousticness_score
```

All candidates from Stage 1 are scored using the formula above, sorted by `final_score` in descending order, and the top N are returned.

**Diversity penalty (always applied)**
While selecting the top results from the exploit and explore pools, songs are picked one at a time. After each pick, remaining candidates by an artist already selected have their score reduced (scaling with how many times that artist has already appeared), so one artist is less likely to fill multiple slots — without ever being hard-excluded. This runs independently of Stage 1/2 and is always applied; there is no parameter to disable it.

**Fallback (used only when exploit + explore can't fill the request)**
If the combined exploit and explore pools still don't reach the requested count (e.g. a niche or nonexistent genre/mood), the system drops all categorical filters and ranks the remaining catalog purely by the Stage 2 numeric score. If even this isn't enough, fewer than k results are returned rather than padding with unrelated songs.

**Output per song**: `Title, Artist, Tier, Score, Explanation`

## 3. RAG-based explanation

For **each** recommended song independently:

1. Query the user's liked-song history for this song's **genre**.
   - If ≥2 genre matches → rank them by feature distance (energy/danceability/acousticness/valence) to this song, take top 2.
   - If exactly 1 genre match → that one is evidence #1; evidence #2 is the closest feature-similarity match from the rest of history (any genre).
   - If 0 genre matches → skip the genre step entirely, rank **all** liked history by feature distance, take top 2.
2. Each song ends up with an ordered evidence list (best → 2nd best).

**Deduplication across the list** (process songs in order):
- Take the top evidence song. If it hasn't been used yet in this recommendation batch → use it, mark as used.
- If it's already used → try the 2nd-best evidence.
- If the 2nd-best is also already used → no evidence attached; explanation falls back to numeric-only (no historical reference).

**Explanation text**:
- Always includes the numeric feature explanation (baseline, from Stage 2 scoring above).
- If evidence exists, append one sentence referencing it:
  - Genre match: *"...and shares the same hip-hop style as [Song A], which you liked before."*
  - Feature match: *"...its energy and danceability are close to [Song B] (pop), which you liked before."*
- The LLM only writes the sentence from the evidence data provided — it must not invent songs or genres not in that data. A guardrail validates that the generated sentence references only the provided evidence.

**Two independent fallback layers:**
- **No evidence at all** (see dedup rule above) → the LLM is never called; the explanation is numeric-only, with no historical reference.
- **Evidence exists, but the LLM is unavailable or fails** (no API key, client init failure, API error/exception, or an empty response) → a template sentence is used instead, built directly from the evidence data (e.g. "this fits your taste, and it shares the same {genre} style as {evidence song}, which you liked before."). This degrades gracefully rather than raising, and is functionally distinct from the no-evidence case — it still references the retrieved evidence, just without LLM-generated phrasing.

## 4. User feedback (per song)

- All 5 recommended songs are shown together, each with its explanation.
- The user is asked which songs (if any) they liked, and which (if any) they disliked — both optional, both can be zero, one, or several of the 5.
- Every marked song (liked or disliked) is logged. Unmarked songs are left neutral and not logged.
- If no songs were marked as disliked (whether the user liked some, all, or marked nothing) → the session ends.
- If any songs were marked as disliked → weights are adjusted once per disliked song, applied in sequence (see rule below), and a fresh batch of 5 is generated with the updated weights. Songs shown in this batch (liked or disliked) are excluded from the next batch.

**Weight adjustment rule (applied once per disliked song, in sequence):**
- Compare the rejected song's features to the target values.
- Find the feature with the smallest gap (i.e., it matched the target but the user still disliked the song).
- Lower that feature's weight by a fixed step, floored at 0 (weights never go negative) — the reasoning: since it matched but didn't drive satisfaction, it's likely not something this user actually cares about.
- **Ties:** if multiple features are tied for smallest gap, the adjustment step is split evenly across them (e.g. 2 tied features each lose half the step) rather than each losing the full step — this keeps the total weight reduction per disliked song constant regardless of how many features tie.
- If multiple songs in the batch are disliked, this is applied once per song in sequence — a feature that comes up as the smallest gap for more than one disliked song accumulates a larger reduction, which is intentional: repeated signal toward the same feature is stronger evidence it doesn't matter to this user.
- Because the diff calculation only compares each song's features to the target (not to the current weights), the order in which disliked songs are processed doesn't change the final result — only how many times the weights dict is updated along the way.

**Log entry fields**: `user_id, song_id, mood/genre preference used this session, feedback, timestamp, weights_used`

## 5. Scope rules

- Weight adjustments are **session-scoped only** — always reset to default weights at the start of a new session, regardless of reused mood/genre.
- Liked/disliked history **never** affects ranking scores directly — it is only used for RAG evidence in explanations.