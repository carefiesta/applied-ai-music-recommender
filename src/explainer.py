"""Write short playlist notes for ranked songs, with or without a language model."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple

from src.retriever import Passage, retrieve

# Words that usually mean the writer invented praise or history that
# this classroom catalog does not have.
FLUFF_PHRASES = (
    "masterpiece",
    "grammy",
    "billboard",
    "chart-topping",
    "chart topping",
    "award-winning",
    "you will fall in love",
    "guaranteed to",
    "best song ever",
)

SPECIALIST_EXAMPLES = """
Example 1
Song: Library Rain by Paper Lanterns (lofi, chill, energy 0.35)
Score reasons: genre match (+2.0); mood match (+1.0); energy closeness (+1.5); acoustic preference (+0.4)
Note: Library Rain is a slow, acoustic lofi track. It fits late-night studying and rainy evenings.
Playlist note: Library Rain by Paper Lanterns is a slow lofi pick. It earned a genre match, a mood match, and a perfect energy closeness score, which is why it fits late-night studying.

Example 2
Song: Gym Hero by Max Pulse (pop, intense, energy 0.93)
Score reasons: genre match (+2.0); energy closeness (+1.5); acoustic preference (+0.5)
Note: Gym Hero is a high-energy pop song built for workouts.
Playlist note: Gym Hero by Max Pulse is a high-energy pop track for a workout. The score comes from a genre match and a close energy fit, not from a soft or acoustic sound.

Example 3
Song: Storm Runner by Voltline (rock, intense, energy 0.91)
Score reasons: genre match (+2.0); mood match (+1.0); energy closeness (+1.5)
Note: Storm Runner is the catalog's only rock song and fits a hard run.
Playlist note: Storm Runner by Voltline is the catalog's rock match. Genre, mood, and energy all scored highly, so it fits a hard run better than the quieter songs.
""".strip()


def notes_for_song(song: Dict, passages: Sequence[Passage], k: int = 2) -> List[Passage]:
    """Retrieve listening notes that mention this song or its tags."""
    query = " ".join(
        [
            str(song.get("title", "")),
            str(song.get("artist", "")),
            str(song.get("genre", "")),
            str(song.get("mood", "")),
        ]
    )
    return retrieve(query, passages, k=k)


def _plain_text(text: str, limit: int = 140) -> str:
    """Drop markdown headings and shrink a note to a short phrase."""
    lines = [line for line in text.splitlines() if not line.strip().startswith("#")]
    snippet = " ".join(" ".join(lines).split()).rstrip(".")
    if len(snippet) > limit:
        snippet = snippet[: limit - 3] + "..."
    return snippet


def template_note(song: Dict, score: float, reasons: str, passages: Sequence[Passage]) -> str:
    """Write a specialist-style note with no language model."""
    title = song.get("title", "This track")
    artist = song.get("artist", "an unknown artist")
    genre = song.get("genre", "unknown")
    mood = song.get("mood", "unknown")
    article = "an" if str(mood).strip()[:1].lower() in "aeiou" else "a"
    first = (
        f"{title} by {artist} is {article} {mood} {genre} song "
        f"with energy {float(song.get('energy', 0)):.2f}."
    )
    reason_text = reasons or "no matching preferences"
    extras = notes_for_song(song, passages, k=1)
    second = f"It scored {score:.1f} from {reason_text}."
    if extras:
        snippet = _plain_text(extras[0].text, limit=140)
        second = (
            f"It scored {score:.1f} from {reason_text}, "
            f"and a note from {extras[0].source} says: {snippet}."
        )
    return f"{first} {second}"


def specialist_prompt(song: Dict, score: float, reasons: str, passages: Sequence[Passage]) -> str:
    """Build the few-shot prompt for the specialist writing style."""
    extras = notes_for_song(song, passages, k=2)
    note_text = "\n".join(f"- ({item.source}) {item.text}" for item in extras) or "- (no extra notes)"
    return f"""You write short playlist notes for a classroom music catalog.

Follow this style exactly:
- Use at most two sentences.
- Name the song title and artist in the first sentence.
- In the second sentence, mention the numeric score or at least one of the score reasons.
- Use only facts from the song row, the score reasons, or the notes below.
- Do not invent instruments, lyrics, awards, or chart history.
- Do not tell the listener they will fall in love with the song.
- Keep a plain, calm tone, like a short card on a playlist.

{SPECIALIST_EXAMPLES}

Now write one playlist note for this song.
Song: {song.get('title')} by {song.get('artist')} ({song.get('genre')}, {song.get('mood')}, energy {float(song.get('energy', 0)):.2f}, acousticness {float(song.get('acousticness', 0)):.2f})
Score: {score:.1f}
Score reasons: {reasons}
Notes:
{note_text}

Playlist note:"""


def baseline_prompt(song: Dict, score: float, reasons: str, passages: Sequence[Passage]) -> str:
    """Build a generic prompt with no style rules. Used only for comparison."""
    extras = notes_for_song(song, passages, k=2)
    note_text = "\n".join(item.text for item in extras)
    return (
        "Write a fun recommendation blurb for this song.\n"
        f"Title: {song.get('title')}\n"
        f"Artist: {song.get('artist')}\n"
        f"Genre: {song.get('genre')}\n"
        f"Mood: {song.get('mood')}\n"
        f"Energy: {song.get('energy')}\n"
        f"Score: {score}\n"
        f"Reasons: {reasons}\n"
        f"Notes: {note_text}\n"
    )


def generate_notes(
    recommendations: Sequence[Tuple[Dict, float, str]],
    passages: Sequence[Passage],
    model=None,
    style: str = "specialist",
) -> List[str]:
    """Write one note per recommended song."""
    notes: List[str] = []
    for song, score, reasons in recommendations:
        if model is not None and getattr(model, "available", False) and style in {"specialist", "baseline"}:
            prompt = (
                specialist_prompt(song, score, reasons, passages)
                if style == "specialist"
                else baseline_prompt(song, score, reasons, passages)
            )
            ok, text = model.generate(prompt)
            if ok:
                notes.append(text)
                continue
            notes.append(
                template_note(song, score, reasons, passages)
                + f" [Wrote this with the template fallback because the language model failed: {text}]"
            )
        else:
            notes.append(template_note(song, score, reasons, passages))
    return notes


def style_metrics(text: str, song: Dict, reasons: str, score: float) -> Dict:
    """Score a note against the specialist style checklist."""
    lowered = text.lower()
    title = str(song.get("title", "")).lower()
    artist = str(song.get("artist", "")).lower()
    words = text.split()
    # Do not treat numbers such as 4.9 or +2.0 as sentence breaks.
    sentence_count_text = re.sub(r"[+-]?\d+\.\d+", "0", text)
    sentence_endings = len([part for part in re.split(r"[.!?]+", sentence_count_text) if part.strip()])
    reason_bits = [part.strip().lower() for part in reasons.split(";") if part.strip()]
    reason_labels = [re.sub(r"\s*\(.*\)$", "", bit) for bit in reason_bits]
    cites_reason = any(label and label in lowered for label in reason_labels)
    cites_score = (
        f"{score:.1f}" in text
        or f"{score:.0f}" in text
        or "score" in lowered
        or cites_reason
        or "genre match" in lowered
        or "mood match" in lowered
        or "energy closeness" in lowered
        or "acoustic preference" in lowered
    )
    checks = {
        "mentions_title": bool(title) and title in lowered,
        "mentions_artist": bool(artist) and artist in lowered,
        "cites_score_or_reason": cites_score,
        "short_enough": len(words) <= 70,
        "two_sentences_or_fewer": sentence_endings <= 2,
        "avoids_fluff": not any(phrase in lowered for phrase in FLUFF_PHRASES),
    }
    passed = sum(1 for value in checks.values() if value)
    return {
        "passed": passed,
        "total": len(checks),
        "ratio": round(passed / len(checks), 2),
        "word_count": len(words),
        "checks": checks,
    }


def format_style_row(label: str, text: str, metrics: Dict) -> str:
    """One comparison block for the command line."""
    failed = [name for name, ok in metrics["checks"].items() if not ok]
    failed_text = ", ".join(failed) if failed else "none"
    return (
        f"{label}: {metrics['passed']}/{metrics['total']} style checks passed "
        f"(words={metrics['word_count']}, missed={failed_text})\n{text}"
    )
