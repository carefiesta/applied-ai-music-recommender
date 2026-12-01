"""Check recommendations, refuse off-topic requests, and score confidence."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

from src.parser import ParsedRequest

SongRow = Dict
Recommendation = Tuple[SongRow, float, str]


@dataclass
class CheckResult:
    """The outcome of the safety and quality checks."""

    allowed: bool
    refused: bool
    refusal_reason: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    confidence: float = 0.0
    kept: List[Recommendation] = field(default_factory=list)
    dropped: List[str] = field(default_factory=list)


def catalog_titles(songs: Sequence[SongRow]) -> Set[str]:
    """Return a casefolded set of titles that exist in the catalog."""
    return {str(song.get("title", "")).strip().casefold() for song in songs if song.get("title")}


def catalog_has_combo(songs: Sequence[SongRow], genre: Optional[str], mood: Optional[str]) -> bool:
    """Return True if at least one song has this genre and mood."""
    if not genre or not mood:
        return True
    wanted_genre = genre.casefold()
    wanted_mood = mood.casefold()
    for song in songs:
        if str(song.get("genre", "")).casefold() == wanted_genre and str(song.get("mood", "")).casefold() == wanted_mood:
            return True
    return False


def keep_catalog_only(
    recommendations: Sequence[Recommendation],
    songs: Sequence[SongRow],
) -> Tuple[List[Recommendation], List[str]]:
    """Drop any row whose title is not in the catalog."""
    allowed = catalog_titles(songs)
    kept: List[Recommendation] = []
    dropped: List[str] = []
    for song, score, reasons in recommendations:
        title = str(song.get("title", "")).strip()
        if title.casefold() in allowed:
            kept.append((song, score, reasons))
        else:
            dropped.append(title or "(missing title)")
    return kept, dropped


def confidence_score(
    parsed: ParsedRequest,
    recommendations: Sequence[Recommendation],
    songs: Sequence[SongRow],
) -> float:
    """Estimate how closely the top results match the parsed request."""
    if parsed.off_topic or not recommendations:
        return 0.0

    top_song, top_score, _reasons = recommendations[0]
    score_part = min(1.0, max(0.0, float(top_score) / 5.0))

    matches = 0
    needed = 0
    if parsed.genre:
        needed += 1
        if str(top_song.get("genre", "")).casefold() == parsed.genre.casefold():
            matches += 1
    if parsed.mood:
        needed += 1
        if str(top_song.get("mood", "")).casefold() == parsed.mood.casefold():
            matches += 1
    coverage = (matches / needed) if needed else 0.6

    combo_penalty = 0.0
    if parsed.genre and parsed.mood and not catalog_has_combo(songs, parsed.genre, parsed.mood):
        combo_penalty = 0.25

    value = (0.55 * score_part) + (0.45 * coverage) - combo_penalty
    return round(min(1.0, max(0.0, value)), 2)


def check_recommendations(
    parsed: ParsedRequest,
    recommendations: Sequence[Recommendation],
    songs: Sequence[SongRow],
    extra_warnings: Optional[Iterable[str]] = None,
) -> CheckResult:
    """Refuse bad requests, drop unknown titles, and attach a confidence score."""
    result = CheckResult(allowed=True, refused=False)
    if extra_warnings:
        result.warnings.extend(extra_warnings)
    result.warnings.extend(parsed.warnings)

    if parsed.off_topic:
        result.allowed = False
        result.refused = True
        result.refusal_reason = "I can only help with music and playlist requests for this catalog."
        result.confidence = 0.0
        return result

    kept, dropped = keep_catalog_only(recommendations, songs)
    result.kept = kept
    result.dropped = dropped
    if dropped:
        result.warnings.append(
            "Dropped titles that are not in the catalog: " + ", ".join(dropped) + "."
        )

    if not kept:
        result.allowed = False
        result.refused = True
        result.refusal_reason = "I could not find a catalog song that I am willing to recommend for this request."
        result.confidence = 0.0
        return result

    if parsed.genre and parsed.mood and not catalog_has_combo(songs, parsed.genre, parsed.mood):
        result.warnings.append(
            f"The catalog has no song that is both {parsed.genre} and {parsed.mood}. "
            "The list shows the closest matches, but the fit is weak."
        )

    result.confidence = confidence_score(parsed, kept, songs)
    if result.confidence < 0.4:
        result.warnings.append("Confidence is low, so treat these picks as a rough match only.")
    return result
