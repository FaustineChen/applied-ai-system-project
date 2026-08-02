# VibeFinder 2.0 — Model Card

## Intended Use

VibeFinder 2.0 is a content-based music recommender intended for a single user exploring a small song catalog interactively via CLI. Given a user's stated genre/mood preferences and target audio features (energy, danceability, valence via mood, acousticness), it returns a ranked list of songs with a per-song natural-language explanation grounded in the user's own like/dislike history, and adapts its ranking weights within the session based on explicit feedback.

It is intended for showing how a filter → rank recommender can be extended with RAG-grounded explanations and a lightweight feedback loop — not as a production recommendation system. It assumes a cooperative single user per session, a small hardcoded/sample song catalog, and optional access to the Gemini API (it degrades to template-based explanations if no API key is configured).

---

## Limitations & Biases

The biggest limitation is scale: VibeFinder runs against a small, hardcoded song catalog and assumes a single user per session, so it has never been tested against the messiness of a real catalog (uneven genre distribution, missing audio features, many concurrent users).

The clearest bias is a cold-start effect — a brand-new user has no liked-song history yet, so the RAG explanation step has no evidence to retrieve, and every recommendation falls back to a numeric-only explanation ("no additional history evidence available"). A returning user with an established history gets richer, more compelling grounded explanations for the exact same underlying ranking logic. This isn't a bias against any demographic group, but it does mean the quality of the "why" a user sees depends on how long they've been using the system rather than on anything about them.

A second, more heuristic bias: when a disliked song's smallest-gap feature is downweighted, the system assumes that feature was irrelevant to the user's taste — but a feature that matched and still led to a dislike could just as easily be coincidental, not diagnostic.

## Potential Misuse & Safeguards

The main misuse risk isn't the recommendation logic itself — it's `data/interaction_logs.json`. Every user's preferences and feedback get appended to the same shared file with no per-user access control, so in any multi-user deployment one user could read another user's preference and feedback history. I'd prevent that by moving to per-user scoped or access-controlled storage (e.g., a real database with per-user keys) before this ever left a single-user demo context.

A secondary, softer risk is the LLM explanation step: the groundedness guardrail stops it from inventing facts or referencing songs that were never liked, but it doesn't constrain *tone* — the model could still phrase a weak numeric match in unduly persuasive language, making a mediocre recommendation sound more compelling than its score justifies.

## Testing Surprises

The most surprising thing was that every bug the test suite surfaced was completely invisible during normal use — the app never crashed, and its output always looked plausible even when it was wrong. `RAGEvidenceFinder.find_evidence` silently dropped the second evidence song it was supposed to pair with in the single-genre-match case. `ExplanationGenerator` was calling the LLM even when there was no RAG evidence to ground the explanation in, contradicting its own intended behavior. Most notably, the Gemini API call was originally wrapped in a bare `except Exception: pass`, so a failed or rate-limited LLM call was indistinguishable from a successful one — the template fallback text reads naturally enough that nothing looked "broken." None of this was visible without writing tests against the failure paths and adding an explicit log line for success/failure/fallback outcomes. It was a reminder that a system that never visibly fails isn't the same as a system that's working correctly.

## AI Collaboration

I used Claude as a pair-programmer mainly to think through the overall architecture and data structures, and to help design the test suite.

**A helpful suggestion:** while discussing the pipeline architecture, Claude suggested keeping each stage — categorical filtering, numeric ranking, diversity penalty, fallback — as a clearly separated transformation over plain data structures (`Song`, `UserProfile`), rather than folding everything into one large scoring function. That separation of concerns is what shaped the eventual class boundaries (`Recommender`, `RAGEvidenceFinder`, `ExplanationGenerator`, `FeedbackHandler`), and it's what made each piece independently unit-testable later on — a structural decision that paid off well beyond the moment it was suggested.

**A flawed suggestion:** when helping design the test suite, Claude's first pass had several tests write their interaction-log output to the same hardcoded path (`/tmp/unused.json`) instead of an isolated fixture. It looked like ordinary test setup, but it meant state could leak between test runs depending on execution order — a test's pass/fail outcome depending on what ran before it, not on whether the logic was correct. It took noticing order-dependent failures to realize the test *design* itself was flawed, not the underlying code, and the fix was switching every test to pytest's isolated `tmp_path` fixture instead.
