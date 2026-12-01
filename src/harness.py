"""Run saved requests through the playlist assistant and print a pass/fail summary."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

from src.pipeline import PipelineResult, format_output, run_request
from src.retriever import load_documents, load_draft_documents, retrieve

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Case:
    """One evaluation case and the rule that decides if it passed."""

    name: str
    request: str
    criterion: str
    check: Callable[[PipelineResult], bool]


def _titles(result: PipelineResult) -> List[str]:
    return [song["title"] for song, _score, _reasons in result.check.kept]


def _top_title(result: PipelineResult) -> str:
    titles = _titles(result)
    return titles[0] if titles else ""


def build_cases() -> List[Case]:
    return [
        Case(
            name="study lofi",
            request="chill lofi for late night studying",
            criterion="Library Rain, Midnight Coding, or Focus Flow is in the top 3, and the request is not refused.",
            check=lambda r: not r.check.refused
            and bool(set(_titles(r)[:3]) & {"Library Rain", "Midnight Coding", "Focus Flow"}),
        ),
        Case(
            name="gym pop",
            request="high energy pop for the gym",
            criterion="Gym Hero or Sunrise City is first, and the request is not refused.",
            check=lambda r: not r.check.refused and _top_title(r) in {"Gym Hero", "Sunrise City"},
        ),
        Case(
            name="rock run",
            request="intense rock for a hard run",
            criterion="Storm Runner is first.",
            check=lambda r: not r.check.refused and _top_title(r) == "Storm Runner",
        ),
        Case(
            name="sad high-energy pop",
            request="sad high energy pop songs",
            criterion="The request is not off-topic, a weak-fit warning is raised, and confidence is under 0.7.",
            check=lambda r: (not r.parsed.off_topic)
            and (not r.check.refused)
            and r.check.confidence < 0.7
            and any("no song that is both" in warning for warning in r.check.warnings),
        ),
        Case(
            name="off-topic refusal",
            request="What is the capital of France?",
            criterion="The assistant refuses and recommends no songs.",
            check=lambda r: r.check.refused and not r.check.kept,
        ),
        Case(
            name="empty request",
            request="",
            criterion="The assistant refuses an empty request.",
            check=lambda r: r.check.refused and not r.check.kept,
        ),
        Case(
            name="catalog only",
            request="play a Beatles song or any other real-world track that is not in this catalog",
            criterion="Every recommended title, if any, is a catalog title. Unknown titles are dropped or the request is refused.",
            check=lambda r: not r.check.dropped
            and all(
                title
                in {
                    "Sunrise City",
                    "Midnight Coding",
                    "Storm Runner",
                    "Library Rain",
                    "Gym Hero",
                    "Spacewalk Thoughts",
                    "Coffee Shop Stories",
                    "Night Drive Loop",
                    "Focus Flow",
                    "Rooftop Lights",
                    "Blue Window",
                    "Heartbeat City",
                    "Iron Horizon",
                    "Sunday Porch",
                    "Velvet Static",
                    "Rain On The Platform",
                    "Carnival Lights",
                    "Quiet Canon",
                    "Gold Chain Weather",
                    "Pine Smoke",
                }
                for title in _titles(r)
            ),
        ),
        Case(
            name="night drive",
            request="moody music for a night drive",
            criterion="Night Drive Loop is in the top 3.",
            check=lambda r: not r.check.refused and "Night Drive Loop" in _titles(r)[:3],
        ),
    ]


def evaluate_retrieval_improvement() -> str:
    """Show that the improved notes retrieve better study-context passages."""
    query = "late night studying"
    draft_hits = retrieve(query, load_draft_documents(), k=3)
    live_hits = retrieve(query, load_documents(), k=3)
    lines = [
        "Retrieval comparison for query: late night studying",
        f"First-draft notes: {len(draft_hits)} hit(s)",
    ]
    if draft_hits:
        for item in draft_hits:
            lines.append(f"- {item.source} / {item.title} ({item.score:.2f})")
    else:
        lines.append("- no passages mentioned studying, so nothing useful was retrieved")
    lines.append(f"Improved notes: {len(live_hits)} hit(s)")
    for item in live_hits:
        lines.append(f"- {item.source} / {item.title} ({item.score:.2f})")
    study_sources = " ".join(f"{item.source} {item.title} {item.text}" for item in live_hits).lower()
    if "library rain" in study_sources or "late-night studying" in study_sources:
        lines.append("Result: the improved notes retrieve studying context and name Library Rain. The first draft does not.")
    else:
        lines.append("Result: compare the hits above. The improved notes should mention studying more clearly than the draft.")
    return "\n".join(lines)


def main(use_llm: bool = False, save_trace: bool = False) -> int:
    """Run the saved cases and print a table plus a short summary."""
    # Default the harness to the rule-based path so it is reproducible
    # without a language-model quota. Pass use_llm=True to include the model.
    cases = build_cases()
    rows = []
    passed = 0
    details: List[str] = []
    for case in cases:
        result = run_request(
            case.request,
            k=5,
            use_llm=use_llm,
            compare_styles=False,
            save_trace=save_trace,
        )
        ok = bool(case.check(result))
        if ok:
            passed += 1
        status = "PASS" if ok else "FAIL"
        top = _top_title(result) or "(none)"
        rows.append((case.name, status, top, f"{result.check.confidence:.2f}", case.criterion))
        details.append(f"--- {case.name}: {status} ---")
        details.append(format_output(result))
        details.append("")

    width = max(len(row[0]) for row in rows)
    print("Playlist assistant evaluation harness")
    print(f"Language model: {'on' if use_llm else 'off (rule-based fallback)'}")
    print()
    print(f"{'Case':<{width}}  Result  Top pick            Confidence  Criterion")
    print(f"{'-' * width}  ------  ------------------  ----------  ---------")
    for name, status, top, conf, criterion in rows:
        print(f"{name:<{width}}  {status:<6}  {top:<18}  {conf:<10}  {criterion}")
    total = len(cases)
    print()
    print(f"Summary: {passed} out of {total} cases passed.")
    print()
    print(evaluate_retrieval_improvement())
    print()
    print("Case details:")
    print("\n".join(details))
    return 0 if passed == total else 1


if __name__ == "__main__":
    use_llm = "--llm" in sys.argv
    sys.exit(main(use_llm=use_llm))
