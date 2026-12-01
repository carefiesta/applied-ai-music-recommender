"""Turn a written listening request into a structured listener profile."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from src.retriever import Passage, tokenize

# Labels that actually appear in data/songs.csv.
CATALOG_GENRES = (
    "pop",
    "lofi",
    "rock",
    "ambient",
    "jazz",
    "synthwave",
    "indie pop",
    "folk",
    "r&b",
    "metal",
    "country",
    "electronic",
    "blues",
    "latin",
    "classical",
    "hip hop",
)

CATALOG_MOODS = (
    "happy",
    "chill",
    "intense",
    "relaxed",
    "moody",
    "focused",
    "sad",
    "romantic",
    "angry",
    "nostalgic",
    "dreamy",
    "peaceful",
)

# Longer aliases are checked first so "indie pop" wins over "pop".
GENRE_ALIASES = {
    "indie pop": "indie pop",
    "indietronica": "indie pop",
    "hip hop": "hip hop",
    "hip-hop": "hip hop",
    "hiphop": "hip hop",
    "rap": "hip hop",
    "r&b": "r&b",
    "r and b": "r&b",
    "rnb": "r&b",
    "lo-fi": "lofi",
    "lo fi": "lofi",
    "lofi": "lofi",
    "synth wave": "synthwave",
    "synthwave": "synthwave",
    "synth": "synthwave",
    "electronic": "electronic",
    "edm": "electronic",
    "classical": "classical",
    "classical music": "classical",
    "ambient": "ambient",
    "metal": "metal",
    "heavy metal": "metal",
    "country": "country",
    "folk": "folk",
    "jazz": "jazz",
    "blues": "blues",
    "latin": "latin",
    "rock": "rock",
    "pop": "pop",
}

MOOD_ALIASES = {
    "heartbreak": "sad",
    "heartbroken": "sad",
    "down": "sad",
    "unhappy": "sad",
    "melancholy": "sad",
    "sad": "sad",
    "peaceful": "peaceful",
    "calm": "peaceful",
    "serene": "peaceful",
    "focused": "focused",
    "focus": "focused",
    "concentrate": "focused",
    "concentration": "focused",
    "romantic": "romantic",
    "romance": "romantic",
    "date night": "romantic",
    "date-night": "romantic",
    "nostalgic": "nostalgic",
    "nostalgia": "nostalgic",
    "dreamy": "dreamy",
    "hazy": "dreamy",
    "angry": "angry",
    "aggression": "angry",
    "aggressive": "angry",
    "intense": "intense",
    "pumped": "intense",
    "hype": "intense",
    "relaxed": "relaxed",
    "mellow": "relaxed",
    "moody": "moody",
    "atmospheric": "moody",
    "chill": "chill",
    "chilled": "chill",
    "happy": "happy",
    "cheerful": "happy",
    "upbeat": "happy",
    "bright": "happy",
    "fun": "happy",
}

HIGH_ENERGY_CUES = {
    "gym",
    "workout",
    "workouts",
    "lifting",
    "exercise",
    "run",
    "running",
    "runner",
    "party",
    "parties",
    "celebration",
    "celebrations",
    "energetic",
    "energy",
    "hype",
    "pumped",
    "intense",
    "hard",
    "loud",
    "pump",
}

LOW_ENERGY_CUES = {
    "study",
    "studying",
    "homework",
    "reading",
    "library",
    "sleep",
    "sleeping",
    "rain",
    "rainy",
    "quiet",
    "calm",
    "peaceful",
    "soft",
    "slow",
    "gentle",
    "focus",
    "focused",
    "coding",
    "desk",
}

ACOUSTIC_YES_CUES = {
    "acoustic",
    "unplugged",
    "folk",
    "classical",
    "piano",
    "library",
    "rain",
    "rainy",
    "coffee",
    "cafe",
    "porch",
}

ACOUSTIC_NO_CUES = {
    "gym",
    "workout",
    "electronic",
    "edm",
    "synthwave",
    "metal",
    "party",
    "club",
}

MUSIC_CUES = {
    "song",
    "songs",
    "music",
    "playlist",
    "track",
    "tracks",
    "tune",
    "tunes",
    "album",
    "listen",
    "listening",
    "vibe",
    "vibes",
    "genre",
    "mood",
    "artist",
    "recommend",
    "recommendation",
    "recommendations",
    "play",
}
MUSIC_CUES.update(CATALOG_GENRES)
MUSIC_CUES.update(tokenize(" ".join(CATALOG_GENRES)))
MUSIC_CUES.update(CATALOG_MOODS)
MUSIC_CUES.update(HIGH_ENERGY_CUES)
MUSIC_CUES.update(LOW_ENERGY_CUES)
MUSIC_CUES.update(ACOUSTIC_YES_CUES)
MUSIC_CUES.update(
    {
        "drive",
        "driving",
        "night",
        "studying",
        "workout",
        "cafe",
        "coffee",
        "date",
        "romantic",
        "party",
        "rain",
        "focus",
        "homework",
        "coding",
        "run",
        "gym",
        "morning",
        "evening",
    }
)


@dataclass
class ParsedRequest:
    """A listener profile plus notes about how it was built."""

    genre: Optional[str] = None
    mood: Optional[str] = None
    energy: float = 0.6
    likes_acoustic: Optional[bool] = None
    off_topic: bool = False
    source: str = "rules"
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    raw_request: str = ""

    def as_prefs(self) -> Dict:
        """Return the keys the catalog scorer already understands."""
        prefs = {
            "genre": self.genre or "",
            "mood": self.mood or "",
            "energy": float(self.energy),
        }
        if self.likes_acoustic is not None:
            prefs["likes_acoustic"] = self.likes_acoustic
        return prefs


def is_off_topic(text: str) -> bool:
    """Return True when the text does not look like a music request."""
    tokens = set(tokenize(text))
    if not tokens:
        return True
    return not any(token in MUSIC_CUES for token in tokens)


def parse_with_rules(
    request: str,
    passages: Optional[Sequence[Passage]] = None,
) -> ParsedRequest:
    """Build a profile from the request, then fill gaps from retrieved notes."""
    request = (request or "").strip()
    parsed = ParsedRequest(raw_request=request, source="rules")
    if not request or is_off_topic(request):
        parsed.off_topic = True
        parsed.warnings.append("This does not look like a music or playlist request.")
        return parsed

    _apply_text(parsed, request, from_notes=False)

    if passages:
        # Only the best-matching notes may fill gaps. Lower-ranked passages
        # can mention other situations (for example, a "sad pop" gap) and
        # should not overwrite a gym or study request.
        note_text = "\n".join(item.text for item in passages[:2])
        _apply_text(parsed, note_text, from_notes=True)

    if parsed.likes_acoustic is None:
        # A soft default: low-energy quiet requests lean acoustic.
        if parsed.energy <= 0.45:
            parsed.likes_acoustic = True
            parsed.notes.append("Assumed acoustic=yes because the energy target is low.")
        elif parsed.energy >= 0.8:
            parsed.likes_acoustic = False
            parsed.notes.append("Assumed acoustic=no because the energy target is high.")

    if not parsed.genre:
        parsed.warnings.append("No catalog genre was found in the request.")
    if not parsed.mood:
        parsed.warnings.append("No catalog mood was found in the request.")
    return parsed


def parse_with_model(request: str, passages: Sequence[Passage], model) -> ParsedRequest:
    """Ask a language model for a profile, then check it against catalog labels."""
    request = (request or "").strip()
    fallback = parse_with_rules(request, passages)
    if not request:
        return fallback

    context = "\n\n".join(f"{item.source}: {item.text}" for item in passages[:4]) or "(no notes)"
    prompt = f"""You turn a listening request into a JSON profile for a small song catalog.

Allowed genres: {", ".join(CATALOG_GENRES)}
Allowed moods: {", ".join(CATALOG_MOODS)}
Energy must be a number between 0 and 1.
likes_acoustic must be true, false, or null.

Use the request first. Use the notes only to fill gaps, and trust the earlier notes more than the later ones. Do not invent a genre or mood that is not in the allowed lists. If the text is not about music or a playlist, set off_topic to true.

Request:
{request}

Notes:
{context}

Return only JSON with these keys:
{{
  "genre": string or null,
  "mood": string or null,
  "energy": number,
  "likes_acoustic": true, false, or null,
  "off_topic": boolean,
  "note": short string
}}
"""
    ok, text = model.generate(prompt)
    if not ok:
        fallback.source = "rules (language model unavailable)"
        fallback.notes.append(f"Used the rule-based parser because the language model failed: {text}")
        return fallback

    data = _extract_json(text)
    if data is None:
        fallback.source = "rules (language model reply was not valid JSON)"
        fallback.notes.append("Used the rule-based parser because the language model reply could not be read.")
        return fallback

    parsed = ParsedRequest(raw_request=request, source="language model")
    parsed.off_topic = bool(data.get("off_topic")) or is_off_topic(request)
    genre = _normalize_genre(str(data.get("genre") or ""))
    mood = _normalize_mood(str(data.get("mood") or ""))
    if data.get("genre") and not genre:
        parsed.warnings.append("The language model suggested a genre that is not in the catalog, so it was dropped.")
    if data.get("mood") and not mood:
        parsed.warnings.append("The language model suggested a mood that is not in the catalog, so it was dropped.")
    parsed.genre = genre
    parsed.mood = mood
    try:
        energy = float(data.get("energy"))
        parsed.energy = min(1.0, max(0.0, energy))
    except (TypeError, ValueError):
        parsed.energy = fallback.energy
        parsed.warnings.append("The language model did not give a usable energy value, so the rule value was kept.")
    likes = data.get("likes_acoustic")
    if likes is True or likes is False:
        parsed.likes_acoustic = likes
    else:
        parsed.likes_acoustic = fallback.likes_acoustic
    if data.get("note"):
        parsed.notes.append(str(data.get("note")).strip())

    # Fill obvious gaps from the rules so a vague model answer still works.
    if not parsed.genre and fallback.genre:
        parsed.genre = fallback.genre
        parsed.notes.append("Filled the genre from the rule-based parser.")
    if not parsed.mood and fallback.mood:
        parsed.mood = fallback.mood
        parsed.notes.append("Filled the mood from the rule-based parser.")
    if parsed.likes_acoustic is None:
        parsed.likes_acoustic = fallback.likes_acoustic
    if parsed.off_topic:
        parsed.warnings.append("This does not look like a music or playlist request.")
    return parsed


def _apply_text(parsed: ParsedRequest, text: str, from_notes: bool) -> None:
    """Fill empty profile fields, or overwrite them when the text is the request itself."""
    genre = _normalize_genre(text)
    mood = _normalize_mood(text)
    energy = _infer_energy(text)
    acoustic = _infer_acoustic(text)

    if genre:
        if not from_notes or not parsed.genre:
            if not parsed.genre or not from_notes:
                parsed.genre = genre
                if from_notes:
                    parsed.notes.append(f"Set genre={genre} from the retrieved notes.")
    if mood:
        if not from_notes or not parsed.mood:
            if not parsed.mood or not from_notes:
                parsed.mood = mood
                if from_notes:
                    parsed.notes.append(f"Set mood={mood} from the retrieved notes.")
    if energy is not None:
        if not from_notes or _energy_was_default(parsed, from_notes):
            if not from_notes or parsed.energy == 0.6:
                parsed.energy = energy
                if from_notes:
                    parsed.notes.append(f"Set energy={energy:.2f} from the retrieved notes.")
    if acoustic is not None:
        if not from_notes or parsed.likes_acoustic is None:
            parsed.likes_acoustic = acoustic
            if from_notes and acoustic is not None:
                parsed.notes.append(
                    f"Set likes_acoustic={'yes' if acoustic else 'no'} from the retrieved notes."
                )


def _energy_was_default(parsed: ParsedRequest, from_notes: bool) -> bool:
    return from_notes and parsed.energy == 0.6


def _infer_energy(text: str) -> Optional[float]:
    lowered = text.lower()
    high = any(cue in lowered for cue in HIGH_ENERGY_CUES)
    low = any(cue in lowered for cue in LOW_ENERGY_CUES)
    if "night drive" in lowered or "late drive" in lowered:
        return 0.75
    if high and low:
        if any(word in lowered for word in ("sad", "heartbreak", "down")) and high:
            return 0.85
        return 0.6
    if high:
        return 0.9
    if low:
        return 0.35
    numbers = re.findall(r"energy\s*(?:of|=|:)?\s*(0?\.\d+|1(?:\.0+)?)", lowered)
    if numbers:
        return min(1.0, max(0.0, float(numbers[0])))
    return None


def _infer_acoustic(text: str) -> Optional[bool]:
    lowered = text.lower()
    yes = any(cue in lowered for cue in ACOUSTIC_YES_CUES)
    no = any(cue in lowered for cue in ACOUSTIC_NO_CUES)
    if yes and not no:
        return True
    if no and not yes:
        return False
    return None


def _first_label(text: str, aliases: dict) -> Optional[str]:
    """Return the earliest catalog label in the text, preferring a longer alias at the same spot."""
    lowered = text.lower()
    best = None  # (start index, -alias length, label)
    for alias, label in aliases.items():
        match = re.search(rf"(?<![a-z]){re.escape(alias)}(?![a-z])", lowered)
        if not match:
            continue
        candidate = (match.start(), -len(alias), label)
        if best is None or candidate < best:
            best = candidate
    return best[2] if best else None


def _normalize_genre(text: str) -> Optional[str]:
    return _first_label(text, GENRE_ALIASES)


def _normalize_mood(text: str) -> Optional[str]:
    return _first_label(text, MOOD_ALIASES)


def _extract_json(text: str) -> Optional[dict]:
    """Read a JSON object from a model reply, including fenced replies."""
    stripped = text.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, re.DOTALL)
    if fenced:
        stripped = fenced.group(1)
    else:
        start = stripped.find("{")
        end = stripped.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        stripped = stripped[start : end + 1]
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return data
