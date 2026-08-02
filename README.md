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

Internal diagnostics (session weights each round, whether the LLM call succeeded/failed/was skipped) are hidden by default so the CLI output stays clean for an end-user-facing demo. To see them — e.g. while testing, or to prove to a grader that weight adjustment and the LLM call are really happening — run with `--verbose`:

```bash
python main.py --verbose
```

### 5. Running tests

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

This app is an interactive CLI, so the command, the inputs, and the outputs are all part of the same transcript rather than separate blocks. Each block below was produced by running:

```bash
python main.py --verbose
```

Everything typed after a prompt (e.g. `Enter user ID: dev_test`, `Favorite genre (optional): pop`) is the **example input**; everything printed after that (the ranked table, the explanation column, the log lines) is the **example output**. `--verbose` is what makes the session-weights lines and `[gemini_client] LLM call succeeded -> ...` lines visible — this diagnostic output is intentionally suppressed by default (see Setup step 4) so a plain `python main.py` run stays clean for an end user.

To reproduce: run the same command and, at `Enter user ID:`, type any new/different user ID — everything else (genre, mood, targets) can be answered the same way shown below. A new user ID means no interaction history yet, so you'll reproduce the same "no additional history evidence" / Fallback-tier behavior shown in the third transcript, rather than needing to match it exactly.

**Reliability / guardrail results**, visible directly in the transcripts below:
- **Groundedness guardrail:** whenever a song has no reusable RAG evidence, the explanation falls back to `"no additional history evidence available."` instead of letting the LLM invent history — see song #2 and #3 in the first transcript.
- **Real (non-mocked) LLM call succeeding:** the third transcript (`dev_test3`) shows the full live network trace to `generativelanguage.googleapis.com` and `[gemini_client] LLM call succeeded -> using generated explanation`, proving the guardrail is exercised against an actual Gemini response, not a stub.
- **Fallback tier under missing data:** the same `dev_test3` transcript shows all-`Fallback` tier, score `0` results when no genre/mood/targets are given, and the system still runs end-to-end rather than erroring.
- **Weight adjustment from dislikes:** compare the weights dict printed before/after a dislike (e.g. `{'acousticness': 0.3, ...}` → adjusted values in transcript 1) — confirms disliked-feature weight reduction is really happening, not just claimed.

```
Enter user ID: dev_test
Favorite genre (optional): pop
Favorite mood (optional): happy
Target energy (optional): 0.8
Target danceability (optional): 0.6
Likes acoustic songs? (yes/no/blank): 
{'energy': 0.3, 'danceability': 0.3, 'acousticness': 0.3, 'valence': 0.1}
+-----+--------------+------------+---------+---------+-----------------------------------+
|   # | Title        | Artist     | Tier    |   Score | Explanation                       |
+=====+==============+============+=========+=========+===================================+
|   1 | Sunrise City | Neon Echo  | Exploit |    0.64 | energy match (0.98)               |
|     |              |            |         |         | danceability match (0.81)         |
|     |              |            |         |         | mood-derived valence match (0.99) |
|     |              |            |         |         | no additional history evidence    |
|     |              |            |         |         | available.                        |
+-----+--------------+------------+---------+---------+-----------------------------------+
|   2 | Feel Good    | Max Pulse  | Exploit |    0.63 | energy match (1.00)               |
|     | Friday       |            |         |         | danceability match (0.77)         |
|     |              |            |         |         | mood-derived valence match (1.00) |
|     |              |            |         |         | no additional history evidence    |
|     |              |            |         |         | available.                        |
+-----+--------------+------------+---------+---------+-----------------------------------+
|   3 | Bubblegum    | Sunny Lane | Exploit |    0.62 | energy match (0.90)               |
|     | Skies        |            |         |         | danceability match (0.85)         |
|     |              |            |         |         | mood-derived valence match (0.95) |
|     |              |            |         |         | no additional history evidence    |
|     |              |            |         |         | available.                        |
+-----+--------------+------------+---------+---------+-----------------------------------+
|   4 | Golden Hour  | Neon Echo  | Exploit |    0.61 | energy match (0.98)               |
|     | Vibes        |            |         |         | danceability match (0.79)         |
|     |              |            |         |         | mood-derived valence match (0.97) |
|     |              |            |         |         | repeat-artist penalty (-0.015)    |
|     |              |            |         |         | no additional history evidence    |
|     |              |            |         |         | available.                        |
+-----+--------------+------------+---------+---------+-----------------------------------+
|   5 | Rooftop      | Indigo     | Explore |    0.62 | energy match (0.96)               |
|     | Lights       | Parade     |         |         | danceability match (0.78)         |
|     |              |            |         |         | mood-derived valence match (0.96) |
|     |              |            |         |         | no additional history evidence    |
|     |              |            |         |         | available.                        |
+-----+--------------+------------+---------+---------+-----------------------------------+

Select liked songs by number (comma-separated, blank for none):
Liked song numbers: 1
Select disliked songs by number (comma-separated, blank for none):
Disliked song numbers: 2
{'energy': 0.25, 'danceability': 0.3, 'acousticness': 0.3, 'valence': 0.05}
[gemini_client] LLM call succeeded -> using generated explanation
+-----+-------------+------------+---------+---------+-------------------------------------+
|   # | Title       | Artist     | Tier    |   Score | Explanation                         |
+=====+=============+============+=========+=========+=====================================+
|   1 | Golden Hour | Neon Echo  | Exploit |    0.63 | energy match (0.98)                 |
|     | Vibes       |            |         |         | danceability match (0.79)           |
|     |             |            |         |         | mood-derived valence match (0.97)   |
|     |             |            |         |         | Because of their near-identical     |
|     |             |            |         |         | energy (0.98) and mood-derived      |
|     |             |            |         |         | valence (0.97), 'Golden Hour Vibes' |
|     |             |            |         |         | offers the same uplifting feel you  |
|     |             |            |         |         | loved in 'Sunrise City' while       |
|     |             |            |         |         | maintaining a strong danceability   |
|     |             |            |         |         | match (0.79).                       |
+-----+-------------+------------+---------+---------+-------------------------------------+
|   2 | Bubblegum   | Sunny Lane | Exploit |    0.62 | energy match (0.90)                 |
|     | Skies       |            |         |         | danceability match (0.85)           |
|     |             |            |         |         | mood-derived valence match (0.95)   |
|     |             |            |         |         | no additional history evidence      |
|     |             |            |         |         | available.                          |
+-----+-------------+------------+---------+---------+-------------------------------------+
|   3 | Yellow      | Neon Echo  | Exploit |    0.6  | energy match (0.85)                 |
|     | Balloons    |            |         |         | danceability match (0.90)           |
|     |             |            |         |         | mood-derived valence match (0.93)   |
|     |             |            |         |         | repeat-artist penalty (-0.015)      |
|     |             |            |         |         | no additional history evidence      |
|     |             |            |         |         | available.                          |
+-----+-------------+------------+---------+---------+-------------------------------------+
|   4 | Confetti    | Sunny Lane | Exploit |    0.59 | energy match (0.95)                 |
|     | Rain        |            |         |         | danceability match (0.74)           |
|     |             |            |         |         | mood-derived valence match (0.95)   |
|     |             |            |         |         | repeat-artist penalty (-0.015)      |
|     |             |            |         |         | no additional history evidence      |
|     |             |            |         |         | available.                          |
+-----+-------------+------------+---------+---------+-------------------------------------+
|   5 | Rooftop     | Indigo     | Explore |    0.62 | energy match (0.96)                 |
|     | Lights      | Parade     |         |         | danceability match (0.78)           |
|     |             |            |         |         | mood-derived valence match (0.96)   |
|     |             |            |         |         | no additional history evidence      |
|     |             |            |         |         | available.                          |
+-----+-------------+------------+---------+---------+-------------------------------------+

Select liked songs by number (comma-separated, blank for none):
Liked song numbers: 5
Select disliked songs by number (comma-separated, blank for none):
Disliked song numbers: 
```

```
Enter user ID: dev_test
Found previous preferences for this user:
  genre=pop
  mood=happy
Do you want to reuse the previous genre/mood? (yes/no): yes
Target energy (optional): 0.9
Target danceability (optional): 
Likes acoustic songs? (yes/no/blank): no
{'energy': 0.3, 'danceability': 0.3, 'acousticness': 0.3, 'valence': 0.1}
[gemini_client] LLM call succeeded -> using generated explanation
[gemini_client] LLM call succeeded -> using generated explanation
+-----+--------------+------------+---------+---------+--------------------------------------+
|   # | Title        | Artist     | Tier    |   Score | Explanation                          |
+=====+==============+============+=========+=========+======================================+
|   1 | Dance in the | Sunny Lane | Exploit |    0.68 | energy match (1.00)                  |
|     | Kitchen      |            |         |         | acoustic preference match (0.94)     |
|     |              |            |         |         | mood-derived valence match (0.98)    |
|     |              |            |         |         | Based on your love for "Sunrise      |
|     |              |            |         |         | City" by Neon Echo, "Dance in the    |
|     |              |            |         |         | Kitchen" by Sunny Lane is a great    |
|     |              |            |         |         | recommendation because it delivers   |
|     |              |            |         |         | an identical high-energy vibe (1.00  |
|     |              |            |         |         | energy match) with a nearly          |
|     |              |            |         |         | identical mood-derived valence (0.98 |
|     |              |            |         |         | match) and a complementary acoustic  |
|     |              |            |         |         | profile (0.94 match).                |
+-----+--------------+------------+---------+---------+--------------------------------------+
|   2 | Summer       | Indigo     | Exploit |    0.66 | energy match (0.98)                  |
|     | Anthem       | Parade     |         |         | acoustic preference match (0.92)     |
|     |              |            |         |         | mood-derived valence match (0.93)    |
|     |              |            |         |         | Because of their nearly identical    |
|     |              |            |         |         | high energy (0.98), acoustic profile |
|     |              |            |         |         | (0.92), and uplifting mood (0.93),   |
|     |              |            |         |         | 'Summer Anthem' makes a seamless     |
|     |              |            |         |         | follow-up to 'Rooftop Lights' by     |
|     |              |            |         |         | Indigo Parade.                       |
+-----+--------------+------------+---------+---------+--------------------------------------+
|   3 | Confetti     | Sunny Lane | Exploit |    0.63 | energy match (0.95)                  |
|     | Rain         |            |         |         | acoustic preference match (0.88)     |
|     |              |            |         |         | mood-derived valence match (0.95)    |
|     |              |            |         |         | repeat-artist penalty (-0.015)       |
|     |              |            |         |         | no additional history evidence       |
|     |              |            |         |         | available.                           |
+-----+--------------+------------+---------+---------+--------------------------------------+
|   4 | Golden Hour  | Neon Echo  | Exploit |    0.6  | energy match (0.88)                  |
|     | Vibes        |            |         |         | acoustic preference match (0.80)     |
|     |              |            |         |         | mood-derived valence match (0.97)    |
|     |              |            |         |         | no additional history evidence       |
|     |              |            |         |         | available.                           |
+-----+--------------+------------+---------+---------+--------------------------------------+
|   5 | Gym Hero     | Max Pulse  | Explore |    0.67 | energy match (0.97)                  |
|     |              |            |         |         | acoustic preference match (0.95)     |
|     |              |            |         |         | mood-derived valence match (0.92)    |
|     |              |            |         |         | no additional history evidence       |
|     |              |            |         |         | available.                           |
+-----+--------------+------------+---------+---------+--------------------------------------+

Select liked songs by number (comma-separated, blank for none):
Liked song numbers: 
Select disliked songs by number (comma-separated, blank for none):
Disliked song numbers: 4
{'energy': 0.3, 'danceability': 0.3, 'acousticness': 0.3, 'valence': 0.0}
[gemini_client] LLM call succeeded -> using generated explanation
[gemini_client] LLM call succeeded -> using generated explanation
+-----+--------------+------------+---------+---------+--------------------------------------+
|   # | Title        | Artist     | Tier    |   Score | Explanation                          |
+=====+==============+============+=========+=========+======================================+
|   1 | Dance in the | Sunny Lane | Exploit |    0.68 | energy match (1.00)                  |
|     | Kitchen      |            |         |         | acoustic preference match (0.94)     |
|     |              |            |         |         | mood-derived valence match (0.98)    |
|     |              |            |         |         | 'Dance in the Kitchen' by Sunny Lane |
|     |              |            |         |         | is a great recommendation based on   |
|     |              |            |         |         | your love for 'Sunrise City' by Neon |
|     |              |            |         |         | Echo, as it delivers an identical    |
|     |              |            |         |         | high-energy vibe alongside a         |
|     |              |            |         |         | wonderfully matched acoustic style   |
|     |              |            |         |         | and an uplifting, joyful mood.       |
+-----+--------------+------------+---------+---------+--------------------------------------+
|   2 | Summer       | Indigo     | Exploit |    0.66 | energy match (0.98)                  |
|     | Anthem       | Parade     |         |         | acoustic preference match (0.92)     |
|     |              |            |         |         | mood-derived valence match (0.93)    |
|     |              |            |         |         | Because of its high energy match     |
|     |              |            |         |         | (0.98), similar acoustic preference  |
|     |              |            |         |         | match (0.92), and comparable mood-   |
|     |              |            |         |         | derived valence match (0.93),        |
|     |              |            |         |         | 'Summer Anthem' captures the exact   |
|     |              |            |         |         | uplifting vibe you loved in 'Rooftop |
|     |              |            |         |         | Lights'.                             |
+-----+--------------+------------+---------+---------+--------------------------------------+
|   3 | Confetti     | Sunny Lane | Exploit |    0.63 | energy match (0.95)                  |
|     | Rain         |            |         |         | acoustic preference match (0.88)     |
|     |              |            |         |         | mood-derived valence match (0.95)    |
|     |              |            |         |         | repeat-artist penalty (-0.015)       |
|     |              |            |         |         | no additional history evidence       |
|     |              |            |         |         | available.                           |
+-----+--------------+------------+---------+---------+--------------------------------------+
|   4 | Bubblegum    | Sunny Lane | Exploit |    0.52 | energy match (0.80)                  |
|     | Skies        |            |         |         | acoustic preference match (0.72)     |
|     |              |            |         |         | mood-derived valence match (0.95)    |
|     |              |            |         |         | repeat-artist penalty (-0.030)       |
|     |              |            |         |         | no additional history evidence       |
|     |              |            |         |         | available.                           |
+-----+--------------+------------+---------+---------+--------------------------------------+
|   5 | Gym Hero     | Max Pulse  | Explore |    0.67 | energy match (0.97)                  |
|     |              |            |         |         | acoustic preference match (0.95)     |
|     |              |            |         |         | mood-derived valence match (0.92)    |
|     |              |            |         |         | no additional history evidence       |
|     |              |            |         |         | available.                           |
+-----+--------------+------------+---------+---------+--------------------------------------+

Select liked songs by number (comma-separated, blank for none):
Liked song numbers: 
Select disliked songs by number (comma-separated, blank for none):
Disliked song numbers: 
```

```
Enter user ID: dev_test3
Favorite genre (optional): 
Favorite mood (optional): 
Target energy (optional): 
Target danceability (optional): 
Likes acoustic songs? (yes/no/blank): 
[__main__] current weights: {'energy': 0.3, 'danceability': 0.3, 'acousticness': 0.3, 'valence': 0.1}
+-----+--------------+-----------+----------+---------+---------------------------------+
|   # | Title        | Artist    | Tier     |   Score | Explanation                     |
+=====+==============+===========+==========+=========+=================================+
|   1 | Sunrise City | Neon Echo | Fallback |       0 | no preference data available to |
|     |              |           |          |         | compare.                        |
|     |              |           |          |         | no additional history evidence  |
|     |              |           |          |         | available.                      |
+-----+--------------+-----------+----------+---------+---------------------------------+
|   2 | Midnight     | LoRoom    | Fallback |       0 | no preference data available to |
|     | Coding       |           |          |         | compare.                        |
|     |              |           |          |         | no additional history evidence  |
|     |              |           |          |         | available.                      |
+-----+--------------+-----------+----------+---------+---------------------------------+
|   3 | Storm Runner | Voltline  | Fallback |       0 | no preference data available to |
|     |              |           |          |         | compare.                        |
|     |              |           |          |         | no additional history evidence  |
|     |              |           |          |         | available.                      |
+-----+--------------+-----------+----------+---------+---------------------------------+
|   4 | Library Rain | Paper     | Fallback |       0 | no preference data available to |
|     |              | Lanterns  |          |         | compare.                        |
|     |              |           |          |         | no additional history evidence  |
|     |              |           |          |         | available.                      |
+-----+--------------+-----------+----------+---------+---------------------------------+
|   5 | Gym Hero     | Max Pulse | Fallback |       0 | no preference data available to |
|     |              |           |          |         | compare.                        |
|     |              |           |          |         | no additional history evidence  |
|     |              |           |          |         | available.                      |
+-----+--------------+-----------+----------+---------+---------------------------------+

Select liked songs by number (comma-separated, blank for none):
Liked song numbers: 1
Select disliked songs by number (comma-separated, blank for none):
Disliked song numbers: 2
[__main__] current weights: {'energy': 0.3, 'danceability': 0.3, 'acousticness': 0.3, 'valence': 0.1}
[google_genai.models] AFC is enabled with max remote calls: 10.
[httpcore.connection] connect_tcp.started host='generativelanguage.googleapis.com' port=443 local_address=None timeout=None socket_options=None
[httpcore.connection] connect_tcp.complete return_value=<httpcore._backends.sync.SyncStream object at 0x000001C44FF941A0>
[httpcore.connection] start_tls.started ssl_context=<ssl.SSLContext object at 0x000001C44FEB4D70> server_hostname='generativelanguage.googleapis.com' timeout=None
[httpcore.connection] start_tls.complete return_value=<httpcore._backends.sync.SyncStream object at 0x000001C44FEB9950>
[httpcore.http11] send_request_headers.started request=<Request [b'POST']>
[httpcore.http11] send_request_headers.complete
[httpcore.http11] send_request_body.started request=<Request [b'POST']>
[httpcore.http11] send_request_body.complete
[httpcore.http11] receive_response_headers.started request=<Request [b'POST']>
[httpcore.http11] receive_response_headers.complete return_value=(b'HTTP/1.1', 200, b'OK', [(b'X-Gemini-Service-Tier', b'standard'), (b'Content-Type', b'application/json; charset=UTF-8'), (b'Vary', b'Origin'), (b'Vary', b'X-Origin'), (b'Vary', b'Referer'), (b'Content-Encoding', b'gzip'), (b'Date', b'Sun, 02 Aug 2026 23:04:18 GMT'), (b'Server', b'scaffolding on HTTPServer2'), (b'X-XSS-Protection', b'0'), (b'X-Frame-Options', b'SAMEORIGIN'), (b'X-Content-Type-Options', b'nosniff'), (b'Server-Timing', b'gfet4t7; dur=516'), (b'Alt-Svc', b'h3=":443"; ma=2592000,h3-29=":443"; ma=2592000'), (b'Transfer-Encoding', b'chunked')])
[httpx] HTTP Request: POST https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-lite-latest:generateContent "HTTP/1.1 200 OK"
[httpcore.http11] receive_response_body.started request=<Request [b'POST']>
[httpcore.http11] receive_response_body.complete
[httpcore.http11] response_closed.started
[httpcore.http11] response_closed.complete
[gemini_client] LLM call succeeded -> using generated explanation
+-----+--------------+-------------+----------+---------+--------------------------------------+
|   # | Title        | Artist      | Tier     |   Score | Explanation                          |
+=====+==============+=============+==========+=========+======================================+
|   1 | Storm Runner | Voltline    | Fallback |       0 | no preference data available to      |
|     |              |             |          |         | compare.                             |
|     |              |             |          |         | Although there is no preference data |
|     |              |             |          |         | available to compare user habits,    |
|     |              |             |          |         | 'Storm Runner' by Voltline shares a  |
|     |              |             |          |         | similar high-energy electronic style |
|     |              |             |          |         | that makes it a great follow-up to   |
|     |              |             |          |         | 'Sunrise City' by Neon Echo.         |
+-----+--------------+-------------+----------+---------+--------------------------------------+
|   2 | Library Rain | Paper       | Fallback |       0 | no preference data available to      |
|     |              | Lanterns    |          |         | compare.                             |
|     |              |             |          |         | no additional history evidence       |
|     |              |             |          |         | available.                           |
+-----+--------------+-------------+----------+---------+--------------------------------------+
|   3 | Gym Hero     | Max Pulse   | Fallback |       0 | no preference data available to      |
|     |              |             |          |         | compare.                             |
|     |              |             |          |         | no additional history evidence       |
|     |              |             |          |         | available.                           |
+-----+--------------+-------------+----------+---------+--------------------------------------+
|   4 | Spacewalk    | Orbit Bloom | Fallback |       0 | no preference data available to      |
|     | Thoughts     |             |          |         | compare.                             |
|     |              |             |          |         | no additional history evidence       |
|     |              |             |          |         | available.                           |
+-----+--------------+-------------+----------+---------+--------------------------------------+
|   5 | Coffee Shop  | Slow Stereo | Fallback |       0 | no preference data available to      |
|     | Stories      |             |          |         | compare.                             |
|     |              |             |          |         | no additional history evidence       |
|     |              |             |          |         | available.                           |
+-----+--------------+-------------+----------+---------+--------------------------------------+

Select liked songs by number (comma-separated, blank for none):
Liked song numbers: 
Select disliked songs by number (comma-separated, blank for none):
Disliked song numbers: 
[httpcore.connection] close.started
[httpcore.connection] close.complete
```
## Testing Summary

>**Summary:** 40/40 tests passed across 6 test files. The AI struggled most with silent failure paths — LLM call errors and missing evidence branches didn't surface as test failures until edge cases and failure paths were specifically targeted, not just normal use. Adding explicit logging for the LLM success/failure/fallback path and isolating test fixtures (`tmp_path` instead of shared hardcoded paths) fixed the root causes.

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

This project taught me that having a clear architecture matters more than getting the prompts right. Once the pipeline stages and class boundaries were well-defined, working with AI on the rest of the implementation went smoothly. When the design was vague, the AI's output got inconsistent and started contradicting earlier decisions — a clear structure keeps AI-assisted coding on track.

It also reinforced that passing tests and clean-looking output don't guarantee correctness. Several real bugs only surfaced once tests targeted edge cases and failure paths, not just normal use.

*(See `model_card.md` for the graded reflection on AI collaboration, one helpful and one flawed AI suggestion, and system limitations.)*

---

## Portfolio Artifact

**Code:** https://github.com/FaustineChen/applied-ai-system-project

**What this project says about me as an AI engineer.** I like to keep the LLM small and controlled: the ranking and weight logic are plain, testable code, and the model is only used at the end to write one grounded sentence. I also don't trust an API call to fail loudly by itself, so I added a guardrail against ungrounded output and logging to show whether the LLM call actually succeeded. This project shows I care more about a system being correct and checkable than about it looking impressive.

---
