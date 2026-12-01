"""Command line for the applied playlist assistant."""

from __future__ import annotations

import argparse
import logging
import sys
from typing import List, Optional

from src.pipeline import format_output, run_request


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Turn a written listening request into a short playlist, "
            "using the catalog scorer plus listening notes."
        )
    )
    parser.add_argument(
        "request",
        nargs="*",
        help="A listening request, for example: chill lofi for late night studying",
    )
    parser.add_argument("--k", type=int, default=5, help="How many songs to return (default: 5)")
    parser.add_argument(
        "--diversity",
        action="store_true",
        help="Turn on the optional diversity penalty from the original recommender.",
    )
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="Do not call a language model. Use the rule-based parser and template notes.",
    )
    parser.add_argument(
        "--compare-styles",
        action="store_true",
        help="Compare the specialist writing style with a generic baseline on the top song.",
    )
    parser.add_argument(
        "--no-log",
        action="store_true",
        help="Do not append a reasoning trace to ai_interactions.md.",
    )
    parser.add_argument(
        "--simulate",
        action="store_true",
        help="Run the original four-profile simulation from src.main instead.",
    )
    parser.add_argument(
        "--harness",
        action="store_true",
        help="Run the saved evaluation cases in src.harness.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print step-by-step log messages.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )
    if args.simulate:
        from src.main import main as simulate_main

        simulate_main()
        return 0
    if args.harness:
        from src.harness import main as harness_main

        return harness_main(use_llm=not args.no_llm)
    request = " ".join(args.request).strip()
    if not request:
        build_parser().print_help()
        print("\nExample: python -m src.cli \"chill lofi for late night studying\"")
        return 2
    result = run_request(
        request,
        k=args.k,
        diversity=args.diversity,
        use_llm=not args.no_llm,
        compare_styles=args.compare_styles,
        save_trace=not args.no_log,
    )
    print(format_output(result))
    return 0 if result.check.allowed else 1


if __name__ == "__main__":
    sys.exit(main())
