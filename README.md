# VibeFinder 2.0

## Original Project (Music Recommender)

This project extends **Music Recommender (Module 3)**, a content-based music recommender built with a two-stage filter → rank pipeline: genre and mood as hard categorical filters, followed by weighted-distance ranking across energy, valence, danceability, and acousticness. It already included an 80/20 exploit/explore split, an artist diversity penalty, and multi-tier fallback logic, but had no explanation generation, no feedback loop, and no logging — it returned a static ranked list and stopped there.

---

## Title and Summary

**VibeFinder 2.0** turns the original static recommender into an interactive, explainable system: it still ranks songs by filtered numeric similarity, but now generates a grounded, per-song explanation for *why* each recommendation was made, learns from the user's likes/dislikes within a session by adjusting feature weights, and logs every interaction. This matters because a recommendation list without explanation is a black box — users are more likely to trust and act on suggestions they can see the reasoning behind, and a system that never adapts to explicit "no" feedback stays static regardless of how wrong it gets.

---

## Architecture Overview

```
User Entry → UserProfile (new or reused)
           → Recommendation Engine
                Stage 0: exclude already-heard history
                Stage 1: categorical filter (exploit 80% match / explore 20% pooled mismatch)
                Stage 2: weighted numeric ranking (energy, valence, danceability, acousticness)
                Diversity penalty (soft, artist-based)
                Fallback (drop filters if pool too small)
           → RAG Explanation Generator (per recommended song)
                Retrieve evidence from liked-song history (genre match, else feature-distance match)
                Deduplicate evidence across the batch
                LLM writes one grounded sentence per song; guardrail rejects ungrounded output
           → User Feedback
                User marks liked/disliked songs (optional, any subset)
                Disliked songs → weight adjustment (lower the smallest-gap feature) → regenerate batch
                No dislikes → session ends
           → Logging (user_id, song_id, preferences used, feedback, timestamp, weights_used)
```

Weight adjustments are session-scoped only and reset at the start of each new session. Liked/disliked history feeds the RAG explanation step but never directly changes ranking scores — those two signals are kept deliberately separate (see Design Decisions).

Full mechanism-level detail (data model, exact scoring formulas, RAG evidence retrieval and dedup logic, weight-adjustment tie-breaking) is in [`IMPLEMENTATION_SPEC.md`](./IMPLEMENTATION_SPEC.md).

---

## Setup Instructions

### 1. Create a virtual environment (optional but recommended)

```bash
python -m venv .venv
source .venv/bin/activate      # Mac or Linux
.venv\Scripts\activate         # Windows
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the example file:

    cp .env.example .env

Then edit `.env` to include your Gemini API key:

    GEMINI_API_KEY=your_api_key_here

If you do not set a Gemini key, you can still run retrieval only mode.

### 4. Run the app

```bash
python main.py
```

### Running tests

Make sure the virtual environment from Setup step 1 is activated in this terminal, then:

```bash
pytest
```

If `pytest` isn't found (e.g. a fresh terminal where the venv isn't activated), run it through the interpreter directly instead:

```bash
python -m pytest
```

Additional tests can be added in `tests/test_recommender.py`.

---

## Design Decisions

**Valence derived from mood, not a separate user field.** `UserProfile` has no `target_valence` field because valence and mood both describe emotional pleasantness — storing both would let a user set contradictory targets for the same underlying signal. The tradeoff is less granular control for users who want to decouple the two.

**Exploit/explore split with pooled strategies instead of fixed sub-quotas.** ~80% of results strictly match the user's genre and mood; the remaining ~20% is split across two explore strategies (genre-match/mood-mismatch and genre-mismatch/mood-match), pooled together rather than each guaranteed a fixed share. This avoids filter-bubble staleness while keeping the bulk of results on-target; the tradeoff is less predictable explore composition per batch.

**Diversity penalty is soft, not a hard exclusion.** An artist's remaining candidates lose score (scaling with how many times they've already been picked) rather than being removed outright. This keeps a genuinely strong match available if nothing else compares, at the cost of not guaranteeing strict per-artist limits.

**Fallback drops categorical filters before numeric ranking is touched.** When exploit + explore can't fill the request (e.g. a niche genre/mood), the system relaxes genre/mood matching first and re-ranks the full catalog by the same numeric score — rather than lowering ranking quality or padding with unrelated songs. If even that isn't enough, it returns fewer than k results instead of introducing irrelevant songs.

**Weight adjustment only touches the feature with the smallest gap, not all features.** On a disliked song, the reasoning is that a feature which *did* match the target but still failed to produce satisfaction is likely not something this user actually cares about — so only that feature's weight is lowered (floored at 0), with ties splitting the adjustment step evenly to keep total reduction constant. This is a heuristic, not a causal model — a matched-but-disliked feature could be coincidental rather than diagnostic. Because the diff is always computed against the target rather than the current weights, adjustment order doesn't change the final result, only how many times the weights dict is written.

**Liked/disliked history feeds RAG explanations only, never ranking directly.** Keeping these two feedback channels separate means the system's numeric ranking stays interpretable and testable independent of the LLM step, and a bad or hallucinated explanation can't silently bias future recommendations. The tradeoff is that explicit feedback takes one full extra step (weight adjustment) to influence ranking, rather than being incorporated immediately.

**RAG evidence deduplication and a groundedness guardrail.** Each explanation sentence is generated only from retrieved evidence (genre-matched or feature-similarity-matched prior likes), with a guardrail that rejects any generated sentence referencing a song or genre not present in that evidence — preventing the LLM from inventing history that doesn't exist. The tradeoff is that if a song has no reusable evidence (already used elsewhere in the batch, or no history at all), the explanation falls back to numeric-only, which is less compelling to the user.

---

## Sample Interactions

*(To be added — paste 2–3 real runs: user input preferences → recommended songs with explanations.)*
```

```

## Testing Summary

**What worked.** The pure scoring/weighting logic (`Recommender.compute_target`, `score_song`, `FeedbackHandler.adjust_weight`) tested cleanly from the start — inputs and outputs are deterministic, so it was mostly a matter of writing down the cases from the spec and checking the numbers by hand.

**What didn't.** Writing the tests surfaced several real bugs and gaps rather than just confirming things worked:
- `RAGEvidenceFinder.find_evidence` was missing the "exactly one genre match" branch from the spec — it returned only that single song instead of pairing it with the closest feature-similarity match from the rest of history, so evidence #2 was silently missing.
- Several tests wrote to the same hardcoded path (`/tmp/unused.json`) instead of an isolated `tmp_path`, so interaction history leaked between test runs and even across test files — tests would pass or fail depending on execution order rather than on the logic being correct.
- `ExplanationGenerator` was calling the LLM even when no RAG evidence existed for a song, contradicting the intended behavior of only calling the LLM when there's evidence to ground the explanation.
- The Gemini API call failures (e.g. quota errors) were being silently swallowed by a bare `except Exception: pass`, so a rate-limited/failed LLM call was indistinguishable from a successful one — the fallback template text looked enough like a real explanation that it wasn't obvious the LLM was never actually being reached.

**What we learned.** Tests that pass don't mean the logic is correct if the test itself is wrong or the test environment is contaminated — several of the failures above were bugs in the tests (bad expected values, shared mutable fixtures), not just in the implementation, and both had to be checked. Silently swallowing exceptions around external API calls makes debugging feel like guesswork; adding a log line for the success/failure/fallback path made it possible to tell at a glance whether a response actually came from the LLM.

```
======================================================== test session starts =========================================================
platform win32 -- Python 3.13.6, pytest-9.1.1, pluggy-1.6.0
rootdir: C:\Users\Faustine Chen\FC\Master\CodePath\AI110\applied-ai-system-project
plugins: anyio-4.14.2
collected 40 items                                                                                                                    

tests\test_explanation_generator.py .....                                                                                       [ 12%]
tests\test_feedback_handler.py .......                                                                                          [ 30%]
tests\test_gemini_client.py ....                                                                                                [ 40%]
tests\test_interaction_log_store.py .                                                                                           [ 42%]
tests\test_rag_evidence_finder.py .......                                                                                       [ 60%]
tests\test_recommender.py ................                                                                                      [100%]

========================================================= 40 passed in 1.59s =========================================================

```

## Reflection

*(A brief, general note on what this project taught you about AI and problem-solving. Keep this high-level — the graded reflection on AI collaboration, one helpful/one flawed AI suggestion, and system limitations belongs in `model_card.md`, not here.)*

---
