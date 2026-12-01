"""Split project documents into passages and rank them by keyword overlap."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, List, Optional, Sequence

DEFAULT_KNOWLEDGE_DIR = Path(__file__).resolve().parents[1] / "data" / "knowledge"

# Drafts stay on disk for the before-and-after comparison. They are not
# searched during a normal recommendation.
SKIP_DIR_NAMES = {"drafts"}

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "for",
    "from",
    "has",
    "in",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "that",
    "the",
    "this",
    "to",
    "with",
}


@dataclass
class Passage:
    """One searchable chunk of a project document."""

    source: str
    title: str
    text: str
    score: float = 0.0


def tokenize(text: str) -> List[str]:
    """Lowercase a string and keep words and short numbers."""
    words = re.findall(r"[a-z0-9&]+", text.lower())
    return [word for word in words if word not in STOPWORDS and len(word) > 1]


def load_documents(knowledge_dir: Optional[Path] = None) -> List[Passage]:
    """Load markdown notes, skipping the drafts folder."""
    root = Path(knowledge_dir) if knowledge_dir is not None else DEFAULT_KNOWLEDGE_DIR
    if not root.exists():
        return []
    passages: List[Passage] = []
    for path in sorted(root.rglob("*.md")):
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        passages.extend(split_markdown(path.read_text(encoding="utf-8"), _rel(path, root)))
    return passages


def load_draft_documents(knowledge_dir: Optional[Path] = None) -> List[Passage]:
    """Load only the first-draft notes, for the retrieval comparison."""
    root = Path(knowledge_dir) if knowledge_dir is not None else DEFAULT_KNOWLEDGE_DIR
    draft_dir = root / "drafts"
    if not draft_dir.exists():
        return []
    passages: List[Passage] = []
    for path in sorted(draft_dir.glob("*.md")):
        passages.extend(split_markdown(path.read_text(encoding="utf-8"), _rel(path, root)))
    return passages


def split_markdown(text: str, source: str) -> List[Passage]:
    """Split a markdown file on headings, keeping each section together."""
    lines = text.splitlines()
    chunks: List[List[str]] = []
    current: List[str] = []
    for line in lines:
        if line.startswith("#") and current:
            chunks.append(current)
            current = [line]
        else:
            current.append(line)
    if current:
        chunks.append(current)

    passages: List[Passage] = []
    for chunk in chunks:
        body = "\n".join(chunk).strip()
        if not body:
            continue
        title = "Untitled"
        for line in chunk:
            stripped = line.strip()
            if stripped.startswith("#"):
                title = stripped.lstrip("#").strip()
                break
        # Skip almost empty heading-only leftovers, but keep short lists.
        if len(tokenize(body)) < 4:
            continue
        passages.append(Passage(source=source, title=title, text=body))
    return passages


def retrieve(
    query: str,
    passages: Sequence[Passage],
    k: int = 5,
    extra_terms: Optional[Iterable[str]] = None,
) -> List[Passage]:
    """Return the top k passages for a query, highest overlap first."""
    if k <= 0:
        return []
    query_tokens = set(tokenize(query))
    if extra_terms:
        query_tokens.update(tokenize(" ".join(extra_terms)))
    if not query_tokens:
        return []

    ranked: List[Passage] = []
    for passage in passages:
        passage_tokens = tokenize(passage.text)
        if not passage_tokens:
            continue
        overlap = [token for token in passage_tokens if token in query_tokens]
        if not overlap:
            continue
        unique_hits = set(overlap)
        # Reward both the number of distinct query terms and how often they appear.
        raw = (2.0 * len(unique_hits)) + (0.25 * len(overlap))
        coverage = len(unique_hits) / len(query_tokens)
        score = round(raw * (0.5 + coverage), 2)
        ranked.append(
            Passage(
                source=passage.source,
                title=passage.title,
                text=passage.text,
                score=score,
            )
        )
    ranked.sort(key=lambda item: (-item.score, item.source, item.title))
    return ranked[:k]


def format_passages(passages: Sequence[Passage]) -> str:
    """Print passages in a short, readable block."""
    if not passages:
        return "No matching notes."
    blocks = []
    for item in passages:
        preview = " ".join(item.text.split())
        if len(preview) > 280:
            preview = preview[:277] + "..."
        blocks.append(f"[{item.source} | {item.title} | score {item.score:.2f}]\n{preview}")
    return "\n\n".join(blocks)


def _rel(path: Path, root: Path) -> str:
    """Show a document path relative to the knowledge folder."""
    try:
        return str(path.relative_to(root))
    except ValueError:
        return path.name
