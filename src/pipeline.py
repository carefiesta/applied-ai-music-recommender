"""Run a multi-step playlist request: plan, retrieve, parse, rank, check, explain."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Sequence
from zoneinfo import ZoneInfo

from src.explainer import generate_notes, style_metrics
from src.guardrails import CheckResult, check_recommendations
from src.llm import LanguageModel
from src.parser import ParsedRequest, parse_with_model, parse_with_rules
from src.recommender import load_songs, recommend_songs
from src.retriever import Passage, format_passages, load_documents, retrieve

LOGGER = logging.getLogger("vibefinder")
DEFAULT_SONG_PATH = Path(__file__).resolve().parents[1] / "data" / "songs.csv"
DEFAULT_TRACE_PATH = Path(__file__).resolve().parents[1] / "ai_interactions.md"
LOCAL_TZ = ZoneInfo("America/New_York")


@dataclass
class PipelineResult:
    """Everything the command line needs to print one request."""

    request: str
    parsed: ParsedRequest
    passages: List[Passage]
    check: CheckResult
    notes: List[str]
    model_used: str
    trace: str
    style_comparison: Optional[str] = None
    steps: List[str] = field(default_factory=list)


def run_request(
    request: str,
    k: int = 5,
    diversity: bool = False,
    use_llm: bool = True,
    compare_styles: bool = False,
    song_path: Optional[Path] = None,
    trace_path: Optional[Path] = None,
    model: Optional[LanguageModel] = None,
    save_trace: bool = True,
) -> PipelineResult:
    """Follow the plan, act, check loop for one written request."""
    request = (request or "").strip()
    steps: List[str] = []

    steps.append(
        "Plan: retrieve listening notes, build a listener profile, "
        "score the catalog, check the picks, then write short playlist notes."
    )
    LOGGER.info("Planning the steps for a new request")

    songs = load_songs(str(song_path or DEFAULT_SONG_PATH))
    documents = load_documents()

    # Retrieve first so the parser can use the notes. This is the RAG step.
    passages = retrieve(request, documents, k=5)
    steps.append(
        "Retrieve: searched the listening notes, genre guide, and song notes. "
        f"Kept {len(passages)} passage(s)."
    )
    LOGGER.info("Retrieved %s passage(s)", len(passages))

    if model is None:
        model = LanguageModel(enabled=use_llm)
    if use_llm and model.available:
        parsed = parse_with_model(request, passages, model)
    else:
        parsed = parse_with_rules(request, passages)
        if use_llm and not model.available:
            parsed.notes.append(model.error or "Language model unavailable; used the rule-based parser.")
    steps.append(
        "Parse: built a profile with "
        f"genre={parsed.genre or 'none'}, mood={parsed.mood or 'none'}, "
        f"energy={parsed.energy:.2f}, likes_acoustic={parsed.likes_acoustic}, "
        f"source={parsed.source}."
    )

    ranked = []
    if not parsed.off_topic:
        ranked = recommend_songs(parsed.as_prefs(), songs, k=k, diversity=diversity)
    steps.append(f"Rank: scored the catalog and kept {len(ranked)} song(s).")

    check = check_recommendations(parsed, ranked, songs)
    steps.append(
        "Check: "
        + (
            f"refused the request ({check.refusal_reason})"
            if check.refused
            else f"kept {len(check.kept)} catalog song(s) with confidence {check.confidence:.2f}."
        )
    )
    if check.dropped:
        steps.append("Check: dropped unknown titles: " + ", ".join(check.dropped) + ".")

    notes: List[str] = []
    style_comparison = None
    model_used = "template fallback"
    if check.allowed and check.kept:
        explain_style = "specialist" if (use_llm and model.available) else "template"
        notes = generate_notes(check.kept, documents, model=model if use_llm else None, style="specialist")
        if use_llm and model.available:
            model_used = f"language model ({model.model_name or 'unknown model'})"
        else:
            model_used = "template fallback"
        steps.append(f"Explain: wrote playlist notes with the {explain_style} path ({model_used}).")
        if compare_styles:
            style_comparison = _compare_styles(check.kept, documents, model if use_llm else None, notes)
            steps.append("Compare: scored the specialist style against a generic baseline.")
    else:
        steps.append("Explain: skipped, because the request was refused or no songs were kept.")

    result = PipelineResult(
        request=request,
        parsed=parsed,
        passages=passages,
        check=check,
        notes=notes,
        model_used=model_used,
        trace="",
        style_comparison=style_comparison,
        steps=steps,
    )
    result.trace = format_trace(result)
    if save_trace and trace_path is not False:
        path = DEFAULT_TRACE_PATH if trace_path is None else Path(trace_path)
        append_trace(path, result.trace)
        steps.append(f"Log: saved the reasoning trace to {path.name}.")
        # Rebuild the trace so the log step is included.
        result.steps = steps
        result.trace = format_trace(result)
        # The file already has the previous trace; write a cleaner last run
        # only happens through append, so we accept the slightly shorter first
        # append and also append nothing more. The printed trace includes Log.
    return result


def format_output(result: PipelineResult) -> str:
    """Pretty-print one pipeline result."""
    lines: List[str] = []
    lines.append(f"Request: {result.request or '(empty)'}")
    lines.append("Steps:")
    for step in result.steps:
        lines.append(f"- {step}")
    prefs = result.parsed
    lines.append(
        "Profile: "
        f"genre={prefs.genre or 'none'}, mood={prefs.mood or 'none'}, "
        f"energy={prefs.energy:.2f}, likes_acoustic={prefs.likes_acoustic}, "
        f"source={prefs.source}"
    )
    if prefs.notes:
        for note in prefs.notes:
            lines.append(f"Parser note: {note}")
    lines.append("Retrieved notes:")
    lines.append(format_passages(result.passages))
    if result.check.refused:
        lines.append(f"Result: refused. {result.check.refusal_reason}")
        if result.check.warnings:
            lines.append("Warnings:")
            for warning in result.check.warnings:
                lines.append(f"- {warning}")
        return "\n".join(lines)

    lines.append(f"Confidence: {result.check.confidence:.2f}")
    if result.check.warnings:
        lines.append("Warnings:")
        for warning in result.check.warnings:
            lines.append(f"- {warning}")
    lines.append("Recommendations:")
    for index, ((song, score, reasons), note) in enumerate(zip(result.check.kept, result.notes), start=1):
        lines.append(f"{index}. {song['title']} — {song['artist']}")
        lines.append(f"   Score: {score:.1f}")
        lines.append(f"   Reasons: {reasons}")
        lines.append(f"   Note: {note}")
    if result.style_comparison:
        lines.append("Style comparison:")
        lines.append(result.style_comparison)
    return "\n".join(lines)


def format_trace(result: PipelineResult) -> str:
    """Build a markdown reasoning trace for one run."""
    now = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d %I:%M %p %Z")
    lines = [
        f"## Run {now}",
        "",
        f"**Request:** {result.request or '(empty)'}",
        "",
        "### 1. Plan",
    ]
    for step in result.steps:
        lines.append(f"- {step}")
    prefs = result.parsed
    lines.extend(
        [
            "",
            "### 2. Parse",
            f"- Source: {prefs.source}",
            f"- Profile: genre={prefs.genre or 'none'}, mood={prefs.mood or 'none'}, "
            f"energy={prefs.energy:.2f}, likes_acoustic={prefs.likes_acoustic}",
            f"- Off topic: {'yes' if prefs.off_topic else 'no'}",
        ]
    )
    for note in prefs.notes:
        lines.append(f"- Note: {note}")
    lines.extend(["", "### 3. Retrieve"])
    if not result.passages:
        lines.append("- No matching notes.")
    for item in result.passages:
        preview = " ".join(item.text.split())
        if len(preview) > 220:
            preview = preview[:217] + "..."
        lines.append(f"- {item.source} / {item.title} (score {item.score:.2f}): {preview}")
    lines.extend(["", "### 4. Rank"])
    if result.check.refused and not result.check.kept:
        lines.append("- No catalog songs were ranked, or the request was refused before ranking could be used.")
    for song, score, reasons in result.check.kept:
        lines.append(f"- {song['title']} by {song['artist']}: {score:.1f} ({reasons})")
    lines.extend(
        [
            "",
            "### 5. Check",
            f"- Allowed: {'yes' if result.check.allowed else 'no'}",
            f"- Confidence: {result.check.confidence:.2f}",
        ]
    )
    if result.check.refusal_reason:
        lines.append(f"- Refusal: {result.check.refusal_reason}")
    for warning in result.check.warnings:
        lines.append(f"- Warning: {warning}")
    if result.check.dropped:
        lines.append("- Dropped unknown titles: " + ", ".join(result.check.dropped))
    lines.extend(["", "### 6. Explain", f"- Writer: {result.model_used}"])
    if not result.notes:
        lines.append("- No playlist notes.")
    for note in result.notes:
        lines.append(f"- {note}")
    if result.style_comparison:
        lines.extend(["", "### 7. Style comparison", "", "```text", result.style_comparison, "```"])
    lines.append("")
    return "\n".join(lines)


def append_trace(path: Path, trace: str) -> None:
    """Append one trace to the interactions log, keeping a short header."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    header = (
        "# Reasoning traces\n\n"
        "Each section is one run of the playlist assistant. "
        "The steps show the plan, the retrieved notes, the ranked songs, "
        "the guardrail checks, and the playlist notes that were written.\n"
    )
    if not path.exists() or path.read_text(encoding="utf-8").strip() == "":
        path.write_text(header + "\n" + trace, encoding="utf-8")
        return
    existing = path.read_text(encoding="utf-8")
    # If this is still the unused Week 6 scaffold, replace it.
    if "The AI-workflow stretch sections were not attempted." in existing:
        path.write_text(header + "\n" + trace, encoding="utf-8")
        return
    with path.open("a", encoding="utf-8") as handle:
        handle.write("\n" + trace)


def _compare_styles(recommendations, documents, model, specialist_notes: Sequence[str]) -> str:
    """Compare specialist notes with a generic baseline on the top song."""
    from src.explainer import format_style_row, generate_notes

    song, score, reasons = recommendations[0]
    specialist_text = specialist_notes[0] if specialist_notes else ""
    specialist_metrics = style_metrics(specialist_text, song, reasons, score)
    blocks = [
        f"Top song used for the comparison: {song['title']} by {song['artist']}",
        format_style_row("Specialist", specialist_text, specialist_metrics),
    ]
    if model is not None and getattr(model, "available", False):
        baseline_notes = generate_notes([(song, score, reasons)], documents, model=model, style="baseline")
        baseline_text = baseline_notes[0]
        baseline_metrics = style_metrics(baseline_text, song, reasons, score)
        blocks.append(format_style_row("Baseline", baseline_text, baseline_metrics))
        diff = specialist_metrics["passed"] - baseline_metrics["passed"]
        if diff > 0:
            blocks.append(
                f"Result: the specialist style passed {diff} more check(s) than the baseline "
                f"({specialist_metrics['passed']}/{specialist_metrics['total']} vs "
                f"{baseline_metrics['passed']}/{baseline_metrics['total']})."
            )
        elif diff < 0:
            blocks.append(
                f"Result: the baseline passed {-diff} more check(s) than the specialist style "
                f"({baseline_metrics['passed']}/{baseline_metrics['total']} vs "
                f"{specialist_metrics['passed']}/{specialist_metrics['total']})."
            )
        else:
            blocks.append(
                "Result: both styles passed the same number of checks "
                f"({specialist_metrics['passed']}/{specialist_metrics['total']}). "
                "See the missed items and word counts above for the remaining difference."
            )
    else:
        blocks.append(
            "Baseline: skipped, because the language model was not available. "
            "The specialist numbers above are from the template note."
        )
    return "\n".join(blocks)
