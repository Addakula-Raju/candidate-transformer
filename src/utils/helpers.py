"""Small, dependency-free utility helpers shared across pipeline stages.

Kept deliberately tiny: anything that grows real logic (normalization,
merging, etc.) belongs in its own module, not here. This module only
hosts cross-cutting concerns like logging configuration and defensive
dict/path access.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Optional


def configure_logging(verbose: bool = False) -> logging.Logger:
    """Configure and return the root pipeline logger.

    Idempotent: calling this multiple times (e.g. once per CLI invocation
    in tests) will not attach duplicate handlers.
    """

    logger = logging.getLogger("candidate_transformer")
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)
    logger.propagate = False
    return logger


def get_by_path(data: Any, path: str) -> Optional[Any]:
    """Resolve a dotted / bracketed path like ``skills[].name`` or
    ``location.city`` against a (possibly nested) dict/list structure.

    Supported syntax:
        * ``a.b.c``      -> nested dict access
        * ``a[0].b``     -> indexed list access
        * ``a[].b``      -> map ``b`` across every element of list ``a``,
                            returning a list of resolved values.

    Returns ``None`` if any segment of the path cannot be resolved,
    rather than raising -- callers decide how to handle missing data
    (this mirrors the pipeline's "never crash, degrade gracefully" rule).
    """

    if not path:
        return None

    tokens = re.findall(r"[^.\[\]]+|\[\]|\[\d+\]", path)
    current: Any = data

    for i, token in enumerate(tokens):
        if current is None:
            return None

        if token == "[]":
            if not isinstance(current, list):
                return None
            remainder = ".".join(_rebuild_remaining(tokens[i + 1 :]))
            if not remainder:
                return current
            return [get_by_path(item, remainder) for item in current]

        if token.startswith("[") and token.endswith("]"):
            try:
                index = int(token[1:-1])
            except ValueError:
                return None
            if not isinstance(current, list) or index >= len(current):
                return None
            current = current[index]
            continue

        if isinstance(current, dict):
            if token not in current:
                return None
            current = current[token]
        else:
            return None

    return current


def _rebuild_remaining(tokens: list) -> list:
    """Re-join already-split path tokens back into dotted-path segments
    so ``get_by_path`` can recurse on the remainder after a ``[]`` map.
    """

    rebuilt: list = []
    for token in tokens:
        if token in ("[]",) or (token.startswith("[") and token.endswith("]")):
            if rebuilt:
                rebuilt[-1] = rebuilt[-1] + token
            else:
                rebuilt.append(token)
        else:
            rebuilt.append(token)
    return rebuilt


def truncate(value: Optional[str], length: int = 80) -> Optional[str]:
    """Truncate a string for safe, compact logging/provenance summaries."""

    if value is None:
        return None
    value = str(value)
    return value if len(value) <= length else value[: length - 3] + "..."
