"""The best scores, kept in a local file."""

import json
from pathlib import Path

SCORES_KEPT = 5


def load_scores(path: Path) -> list[int]:
    """Return the saved scores, best first. The list is empty before the first game."""
    if not path.exists():
        return []
    scores = json.loads(path.read_text())
    if not isinstance(scores, list) or not all(type(score) is int for score in scores):
        raise ValueError(f"{path} must hold a list of whole numbers, got {scores!r}")
    return scores


def add_score(path: Path, score: int) -> list[int]:
    """Save the score if it is one of the best. Return the saved scores, best first."""
    scores = sorted([*load_scores(path), score], reverse=True)[:SCORES_KEPT]
    # A failed save must not damage the old file.
    new_file = path.with_suffix(".new")
    new_file.write_text(json.dumps(scores))
    new_file.replace(path)
    return scores
