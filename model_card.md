# Model Card: VibeFinder Applied

## Model name

**VibeFinder Applied 1.0**

This is a classroom playlist guide built on top of the Module 3 Music Recommender Simulation, which I had labeled VibeFinder 1.0. The name still refers to the same scoring recipe. The new version adds document lookup, a written-request parser, guardrails, and short playlist notes.

## Intended use

The system is meant to turn one written listening request into a short ranked playlist, show why each song scored the way it did, and point back to the notes it used. It is for a student exploring how a content-based recommender can be made a little more careful, not for a real music service.

It assumes the listener is asking about music in this 20-song classroom catalog. It should not be used to choose what a real person hears, to decide which artists get promoted, or to judge whether a song is good. The songs are made-up examples. The score is a match to a profile, not a measure of quality.

## How the system works

The catalog scorer from Module 3 is unchanged. A matching genre adds 2.0 points. A matching mood adds 1.0 point. Energy can add up to 1.5 points when the song is close to the target. Acoustic taste adds a smaller nudge. Songs are sorted from highest score to lowest.

Around that scorer I added a few steps. The program first searches listening notes, a genre guide, and short song write-ups. It then builds a listener profile from the request and from the best matching notes. After the list is ranked, a check drops any title that is not in the catalog, refuses questions that are not about music, and attaches a confidence score. A short playlist note is written last, either by a language model that follows a few-shot style or by a template that uses the same score reasons.

If a language-model key is missing, or if a request hits a rate limit, the same path still runs. The program does not invent a model reply to hide the failure.

## Data

The catalog still has 20 made-up songs in `data/songs.csv`. The score uses genre, mood, energy, and acousticness. Tempo, valence, and danceability are stored and still not used in the score.

The new documents live in `data/knowledge/`. `listening_contexts.md` maps everyday situations, such as studying or a gym session, to the kinds of songs in the catalog. `genre_guide.md` explains exact labels, including the fact that indie pop is not scored as pop. `song_notes.md` has a short paragraph for each title. The first, thinner draft of those notes is kept in `data/knowledge/drafts/song_notes_v1.md` so the retrieval improvement can be compared.

There is still no listening history, no lyrics, and no real chart data.

## Limitations or biases in your system?

The same genre bias from Module 3 is still here, and it is easier to see now that a person can type a request in ordinary language. Genre is worth 2.0 points and mood is worth 1.0, so "sad high energy pop" still puts Sunrise City and Gym Hero first. Those songs are pop and close to energy 0.90, but they are not sad. The only sad songs in the file are slow and not pop. The new warning says the catalog has no song that is both pop and sad, and the confidence score for that run was 0.32. That is better than staying silent, but the ranked list is still shaped by the old weights.

Other limits remain. Labels have to match exactly, so `indie pop` does not count as `pop`. The catalog is small and uneven: one rock song, two pop songs, and no sad pop song. The retriever is a simple keyword search, not a trained retrieval model, so a poorly worded note can pull in the wrong situation. I saw this during testing, when a gym request briefly inherited a "sad" mood from a lower-ranked note about a catalog gap. I changed the parser so only the two best passages may fill missing profile fields, but a keyword retriever can still be messy.

The language-model notes can also sound more confident than the score deserves if I am not careful. That is why the specialist style has to mention the score or a reason, and why the fallback template is built from those reasons directly.

## Could your AI be misused, and how would you prevent that?

The most likely misuse is treating this like a real recommendation engine: trusting a confident note, assuming a missing style exists, or thinking a high score means a song is "good." Someone could also try to get the language model to talk about things other than this catalog, or to praise a song that was never in the file.

The main protections are already in the program. Off-topic questions, such as "What is the capital of France?", are refused and no songs are returned. Recommended titles are checked against the catalog, and unknown titles are dropped. When a requested genre and mood do not exist together, the program has to say the fit is weak. Playlist notes are not allowed to invent awards or chart history, and the specialist style is scored against that rule. I would not connect this project to a live user account, a paid playlist, or a real artist catalog without a much larger data set and a human review step.

## What surprised you while testing reliability?

Two things surprised me. The first was that "sad high energy pop" still failed in the same way it did in Module 3, even after I added notes that clearly say the catalog has no such song. The notes helped the program warn me, but they did not change the math. Sunrise City still outranked the actually sad songs. I had started to hope that lookup alone would fix the list. It fixed the explanation, not the ranking.

The second surprise was how quickly a useful note could also cause a new bug. After I improved the documents, a gym request retrieved a passage about the "sad pop" gap because those words appeared together in the gap discussion. The parser then set the mood to sad, and the confidence score dropped for a request that should have been easy. Reliability was not only about the language model making things up. It was also about my own notes leaking into the wrong step. Limiting profile fill to the top two passages, and preferring the earliest genre label in the text, made the gym and night-drive cases stable again. The harness then passed 8 of 8 saved cases on the rule-based path.

I was also surprised, in a more practical way, when the language model hit a free-tier rate limit (`429 RESOURCE_EXHAUSTED`) after a few runs. The program fell back to rules and templates instead of stopping or inventing text. That was the behavior I wanted, but I had not expected to hit the limit so soon.

## Describe your collaboration with AI: one suggestion accepted and one not accepted as written

I used a language model as a coding helper while I designed the new steps, and I also used a language model inside the project for optional parsing and note writing. In both cases I still ran the program, read the output, and kept the parts that I could check.

### One suggestion accepted

One suggestion I accepted was to retrieve the listening notes first, and only then build the listener profile, instead of guessing the whole profile from the request sentence alone. That idea fit the project well. A request such as "music for late night studying" does not have to say "lofi," but the improved notes do. Once the retriever started running before the parser, that request could pick up genre, energy, and acoustic taste from the documents, and Library Rain rose to the top. I kept this design because I could see the passages in the output and because the first-draft notes failed the same query.

### One suggestion not accepted as written

One suggestion I did not accept as written was to let the language model choose the songs itself, and to use my point-based scorer only as a backup. That would have been harder to test, easier to invent a title, and it would have hidden the reason strings that already explain a score. It also felt like too large a change for a project that is supposed to extend the Module 3 recommender, not throw it away. I kept the scorer as the only ranker. The language model may help read the request and write a short note, but a recommended title still has to survive the catalog check.

## Testing and evaluation

`python -m pytest` had 31 passing tests when I recorded the evidence. `python -m src.harness` passed 8 of 8 saved cases on the rule-based path, including the off-topic refusal and the weak-fit warning for sad high-energy pop. A style comparison on Library Rain showed the specialist note passing 6 of 6 checks and the generic baseline passing 4 of 6. The longer command output lives in `logs/` and in `ai_interactions.md`.
