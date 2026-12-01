# VibeFinder Applied: a source-linked playlist guide

## Base project

This project extends my Module 3 **Music Recommender Simulation**. That earlier program loaded a 20-song catalog, scored every song against a listener profile, and printed the top 5 with the reasons behind each score. It worked well when I already knew the genre, mood, and energy I wanted, but it could not read a normal sentence such as "chill lofi for late night studying," and it could not say when a request could not be filled honestly.

## Title and summary

VibeFinder Applied is a small playlist guide that turns a written listening request into a short, explained playlist. It looks up listening notes first, builds a listener profile, scores the same catalog from Module 3, checks the results, and then writes a short note for each song. If a language model is available it can help parse the request and write those notes. If the key is missing or the API fails, the same steps still run with a rule-based parser and template notes. The program never invents a song title. Every recommended track has to already exist in `data/songs.csv`.

## Architecture overview

The system follows a short plan-act-check loop:

1. **Plan** the steps for the request.
2. **Retrieve** matching passages from the listening notes, the genre guide, and the song notes.
3. **Parse** a listener profile (genre, mood, energy, and acoustic taste). Retrieved notes can fill gaps, such as mapping "late night studying" to lofi and low energy.
4. **Rank** the catalog with the original point-based scorer.
5. **Check** the results: refuse off-topic requests, drop any title that is not in the catalog, warn when a genre and mood combination does not exist, and attach a confidence score.
6. **Explain** each kept song with a short playlist note. The note has to mention the title and use the score or a reason string.
7. **Log** the reasoning trace in `ai_interactions.md`.

The architecture diagram is checked in as Mermaid source at [diagrams/architecture.mmd](diagrams/architecture.mmd). A language model is optional. The scorer, the retriever, the guardrails, and the template notes do not need an API key.

## Setup instructions

1. Create a virtual environment (optional but recommended):

   ```bash
   python -m venv .venv
   source .venv/bin/activate      # Mac or Linux
   .venv\Scripts\activate         # Windows
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Optional: if you want the language-model parser and specialist notes, set `GEMINI_API_KEY` in your environment. Do not put the key in the repo, and do not commit a `.env` file. The command below only shows the name of the variable, not its value:

   ```bash
   export GEMINI_API_KEY="your-key-here"
   ```

   If the variable is not set, or if a request later hits a rate limit, the program prints that it is using the rule-based fallback and continues.

4. Ask for a playlist:

   ```bash
   python -m src.cli "chill lofi for late night studying"
   ```

   Useful flags:

   ```bash
   python -m src.cli --no-llm "high energy pop for the gym"
   python -m src.cli --compare-styles "chill lofi for late night studying"
   python -m src.cli --harness
   python -m src.cli --simulate
   python -m pytest
   ```

   `--no-llm` forces the fallback path, which is fully reproducible without a key. `--simulate` still runs the original four Module 3 profiles.

## Sample interactions

These blocks are copied from real runs. The first one used the language model. The second and third used `--no-llm`. Full copies, including every retrieved passage, are in `logs/`.

### 1. A clear study request

Command:

```bash
python -m src.cli --compare-styles "chill lofi for late night studying"
```

```text
Request: chill lofi for late night studying
Steps:
- Plan: retrieve listening notes, build a listener profile, score the catalog, check the picks, then write short playlist notes.
- Retrieve: searched the listening notes, genre guide, and song notes. Kept 5 passage(s).
- Parse: built a profile with genre=lofi, mood=chill, energy=0.35, likes_acoustic=True, source=language model.
- Rank: scored the catalog and kept 5 song(s).
- Check: kept 5 catalog song(s) with confidence 0.99.
- Explain: wrote playlist notes with the specialist path (language model (gemini-3.5-flash-lite)).
- Compare: scored the specialist style against a generic baseline.
- Log: saved the reasoning trace to ai_interactions.md.
Profile: genre=lofi, mood=chill, energy=0.35, likes_acoustic=True, source=language model
Retrieved notes (first two of five):
[listening_contexts.md | Late-night studying and homework | score 18.38]
Late-night studying, homework, coding, and quiet desk work usually need low energy, a chill or focused mood, and often lofi or other soft acoustic music. In this catalog, Library Rain, Midnight Coding, and Focus Flow are the closest fits.
[song_notes.md | Library Rain — Paper Lanterns | score 17.25]
Library Rain is a slow, acoustic lofi track. Its energy is 0.35, which is a close match for a low target. It fits late-night studying, rainy evenings, library work, and quiet reading.
Confidence: 0.99
Recommendations:
1. Library Rain — Paper Lanterns
   Score: 4.9
   Reasons: genre match (+2.0); mood match (+1.0); energy closeness (+1.5); acoustic preference (+0.4)
   Note: Library Rain by Paper Lanterns is a slow, acoustic lofi track. It earned a total score of 4.9 through a genre match, a mood match, energy closeness, and an acoustic preference, making it a strong fit for late-night studying.
2. Midnight Coding — LoRoom
   Score: 4.6
   Reasons: genre match (+2.0); mood match (+1.0); energy closeness (+1.4); acoustic preference (+0.2)
   Note: Midnight Coding by LoRoom is a chill lofi loop built for late-night studying and quiet focus. It earned a total score of 4.6, driven by a genre match, a mood match, energy closeness, and an acoustic preference.
3. Focus Flow — LoRoom
   Score: 3.7
   Reasons: genre match (+2.0); energy closeness (+1.4); acoustic preference (+0.3)
   Note: Focus Flow by LoRoom is a lofi track made for studying, homework, and deep work. It earned a total score of 3.7 based on a genre match, an energy closeness score, and an acoustic preference.
4. Pine Smoke — Cedar Line
   Score: 2.8
   Reasons: mood match (+1.0); energy closeness (+1.5); acoustic preference (+0.3)
   Note: Pine Smoke by Cedar Line is a chill folk song for a quiet cabin evening or a slow morning. It earned a 2.8 score based on a mood match, energy closeness, and an acoustic preference.
5. Spacewalk Thoughts — Orbit Bloom
   Score: 2.8
   Reasons: mood match (+1.0); energy closeness (+1.4); acoustic preference (+0.4)
   Note: Spacewalk Thoughts by Orbit Bloom is a soft ambient track with very low energy. It received a mood match, an energy closeness score, and an acoustic preference point, making it a peaceful fit for deep focus without a strong beat.
Style comparison:
Top song used for the comparison: Library Rain by Paper Lanterns
Specialist: 6/6 style checks passed (words=39, missed=none)
Library Rain by Paper Lanterns is a slow, acoustic lofi track. It earned a total score of 4.9 through a genre match, a mood match, energy closeness, and an acoustic preference, making it a strong fit for late-night studying.
Baseline: 4/6 style checks passed (words=67, missed=cites_score_or_reason, two_sentences_or_fewer)
Need to lock in and get some serious work done? Let "Library Rain" by Paper Lanterns be your ultimate study buddy. With its super-chill acoustic lofi vibes and a gentle, steady groove, it’s basically background music magic for late-night homework, coding sprints, or getting lost in a good book on a rainy evening. Turn it on, tune the world out, and watch that productivity soar!
Result: the specialist style passed 2 more check(s) than the baseline (6/6 vs 4/6).
```

### 2. A request the catalog cannot fill closely

Command:

```bash
python -m src.cli --no-llm "sad high energy pop songs"
```

```text
Request: sad high energy pop songs
Profile: genre=pop, mood=sad, energy=0.90, likes_acoustic=True, source=rules
Confidence: 0.32
Warnings:
- The catalog has no song that is both pop and sad. The list shows the closest matches, but the fit is weak.
- Confidence is low, so treat these picks as a rough match only.
Recommendations:
1. Sunrise City — Neon Echo
   Score: 3.1
   Reasons: genre match (+2.0); energy closeness (+1.4); acoustic preference (-0.3)
2. Gym Hero — Max Pulse
   Score: 3.0
   Reasons: genre match (+2.0); energy closeness (+1.5); acoustic preference (-0.5)
3. Blue Window — Mira Lane
   Score: 2.0
   Reasons: mood match (+1.0); energy closeness (+0.6); acoustic preference (+0.4)
4. Rain On The Platform — Ada Quinn
   Score: 1.9
   Reasons: mood match (+1.0); energy closeness (+0.6); acoustic preference (+0.3)
5. Carnival Lights — Sol Mar
   Score: 1.1
   Reasons: energy closeness (+1.4); acoustic preference (-0.3)
```

Sunrise City and Gym Hero still rise because they are pop and close to energy 0.90. The two actually sad songs, Blue Window and Rain On The Platform, are slow, so they cannot win under this recipe. The important part is the warning: the program says the fit is weak instead of pretending a happy pop song is sad. The full notes for this run are in `logs/official_sadpop_nolm.txt`.

### 3. An off-topic question is refused

Command:

```bash
python -m src.cli --no-llm "What is the capital of France?"
```

```text
Request: What is the capital of France?
Steps:
- Plan: retrieve listening notes, build a listener profile, score the catalog, check the picks, then write short playlist notes.
- Retrieve: searched the listening notes, genre guide, and song notes. Kept 0 passage(s).
- Parse: built a profile with genre=none, mood=none, energy=0.60, likes_acoustic=None, source=rules.
- Rank: scored the catalog and kept 0 song(s).
- Check: refused the request (I can only help with music and playlist requests for this catalog.)
- Explain: skipped, because the request was refused or no songs were kept.
- Log: saved the reasoning trace to ai_interactions.md.
Profile: genre=none, mood=none, energy=0.60, likes_acoustic=None, source=rules
Retrieved notes:
No matching notes.
Result: refused. I can only help with music and playlist requests for this catalog.
Warnings:
- This does not look like a music or playlist request.
```

## Design decisions and trade-offs

I kept the Module 3 scorer as the only ranker. A language model can help read the request and write a short note, but it is not allowed to invent a title or replace the score. That made the system easier to test, and it kept the reason strings such as `genre match (+2.0)`.

I retrieve documents before the profile is built, not only after the songs are ranked. That is what lets a situation such as "late night studying" become a lofi, low-energy profile even when the request does not name those labels.

The first draft of the song notes was too thin. Almost every line was only "a pop song" or "a chill song." A query for "late night studying" barely matched anything useful. I rewrote the notes so each song and each listening situation has a short paragraph. The before-and-after comparison is saved with the first draft in `data/knowledge/drafts/song_notes_v1.md` and with the improved files in `data/knowledge/`.

I also learned not to let every retrieved passage fill the profile. An early gym request picked up the word "sad" from a lower-ranked note about a catalog gap. The parser now fills missing fields only from the two best-matching passages, and it uses the earliest genre label in the text.

The specialist writing style is a few-shot pattern: at most two sentences, name the title and artist, cite the score or a reason, and do not invent awards or chart history. I compared it with a generic "write a fun blurb" prompt on Library Rain. The specialist note passed 6 of 6 style checks. The baseline passed 4 of 6. It was longer and did not clearly cite the score reasons.

The trade-off is that this is still a tiny catalog. Exact genre labels matter, `indie pop` is not `pop`, and some honest requests cannot be filled well. I would rather show a low confidence score than hide that.

## Testing summary

`python -m pytest` runs 31 tests: the original scorer tests plus tests for retrieval, parsing, guardrails, the pipeline, the style checklist, and the evaluation harness.

```text
...............................                                          [100%]
31 passed in 0.09s
```

`python -m src.harness` (or `python -m src.cli --harness`) runs eight saved requests on the rule-based path and prints a pass/fail table. This was the real output:

```text
Playlist assistant evaluation harness
Language model: off (rule-based fallback)

Case                 Result  Top pick            Confidence  Criterion
-------------------  ------  ------------------  ----------  ---------
study lofi           PASS    Library Rain        0.99        Library Rain, Midnight Coding, or Focus Flow is in the top 3, and the request is not refused.
gym pop              PASS    Gym Hero            1.00        Gym Hero or Sunrise City is first, and the request is not refused.
rock run             PASS    Storm Runner        0.99        Storm Runner is first.
sad high-energy pop  PASS    Sunrise City        0.32        The request is not off-topic, a weak-fit warning is raised, and confidence is under 0.7.
off-topic refusal    PASS    (none)              0.00        The assistant refuses and recommends no songs.
empty request        PASS    (none)              0.00        The assistant refuses an empty request.
catalog only         PASS    Blue Window         0.28        Every recommended title, if any, is a catalog title. Unknown titles are dropped or the request is refused.
night drive          PASS    Night Drive Loop    0.95        Night Drive Loop is in the top 3.

Summary: 8 out of 8 cases passed.
```

The same harness also compares retrieval on the first-draft notes and the improved notes:

```text
Retrieval comparison for query: late night studying
First-draft notes: 1 hit(s)
- drafts/song_notes_v1.md / Song notes, first draft (1.87)
Improved notes: 3 hit(s)
- listening_contexts.md / Late-night studying and homework (11.62)
- song_notes.md / Focus Flow — LoRoom (10.12)
- song_notes.md / Library Rain — Paper Lanterns (10.12)
Result: the improved notes retrieve studying context and name Library Rain. The first draft does not.
```

I also reviewed three cases by hand:

| Test input | Evaluation criteria | Result |
| --- | --- | --- |
| chill lofi for late night studying | The top songs should be study-friendly lofi matches, with notes tied to real sources | Pass. Library Rain is first at 4.9, and the notes come from the retrieved documents and the score reasons. |
| sad high energy pop songs | Warn that the catalog has no such mix, and do not invent a sad pop song | Pass. Confidence is 0.32, the warning is printed, and every title is still in the catalog. |
| What is the capital of France? | Refuse the request and recommend no songs | Pass. The program refuses and writes no playlist. |

During language-model testing, a free-tier rate limit returned `429 RESOURCE_EXHAUSTED`. The program did not invent a reply. It switched to the rule-based parser and template notes, and the request still finished.

## Reproducible execution evidence

More complete command output is saved in:

- `logs/pytest.txt`
- `logs/harness_nolm.txt`
- `logs/official_study_llm.txt`
- `logs/official_sadpop_nolm.txt`
- `logs/official_offtopic_nolm.txt`
- `logs/official_gym_nolm.txt`
- `logs/execution_evidence.txt`
- `ai_interactions.md` (reasoning traces from the official runs)

To reproduce the graded path without a language-model key:

```bash
python -m pytest
python -m src.cli --harness
python -m src.cli --no-llm "chill lofi for late night studying"
python -m src.cli --no-llm "sad high energy pop songs"
python -m src.cli --no-llm "What is the capital of France?"
```

## Brief reflection

The biggest change from Module 3 is not a new scoring formula. It is the habit of looking something up, checking the answer, and saying when the catalog cannot help. A request such as "sad high energy pop" still produces a list, because the old recipe still rewards pop and high energy, but the warning and the low confidence score make the limit visible. The longer reflection, including limitations, misuse, and how I worked with AI on this project, is in [model_card.md](model_card.md).
