"""Step-by-step differ: compares an expected trace (a cassette) with an actual trace (a live run or a
replay) and reports every divergence with its path, category and severity.

Steps are compared by index. A structural change (a different step kind, or a missing or extra step)
is reported at the first position where the traces disagree, so the first divergence usually names
the decision that changed. Latency is compared too: fixture latencies are deterministic.
"""

import re
from typing import Any

from ..contracts import DiffReport, Divergence, canonical_steps

MAX_LISTED = 50

# top-level field -> (category, severity)
_FIELD_RULES: dict[str, tuple[str, str]] = {
    "verdict": ("decision_changed", "high"),
    "reason": ("decision_changed", "high"),
    "action": ("decision_changed", "high"),
    "prompt_sha256": ("input_drift", "high"),
    "tool": ("input_drift", "high"),
    "args": ("input_drift", "medium"),
    "status": ("outcome_changed", "high"),
    "outcome": ("outcome_changed", "high"),
    "answer": ("output_changed", "medium"),
    "output_text": ("output_changed", "medium"),
    "attempts": ("outcome_changed", "medium"),
    "elapsed_ms": ("outcome_changed", "low"),
    "latency_ms": ("outcome_changed", "low"),
}


def classify(path: str) -> tuple[str, str]:
    head = re.split(r"[.\[]", path, maxsplit=1)[0]
    return _FIELD_RULES.get(head, ("output_changed", "low"))


def _walk(
    index: int, kind: str, expected: Any, actual: Any, path: str, out: list[Divergence]
) -> None:
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(set(expected) | set(actual)):
            child = f"{path}.{key}" if path else key
            if key not in expected or key not in actual:
                _add(out, index, kind, child, expected.get(key), actual.get(key))
            else:
                _walk(index, kind, expected[key], actual[key], child, out)
        return
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            _add(out, index, kind, f"{path}.length", len(expected), len(actual))
        for position, (left, right) in enumerate(zip(expected, actual, strict=False)):
            _walk(index, kind, left, right, f"{path}[{position}]", out)
        return
    if expected != actual:
        _add(out, index, kind, path, expected, actual)


def _add(
    out: list[Divergence], index: int, kind: str, path: str, expected: Any, actual: Any
) -> None:
    category, severity = classify(path)
    out.append(
        Divergence(
            index=index,
            step_kind=kind,
            path=path,
            category=category,
            severity=severity,
            expected=expected,
            actual=actual,
        )
    )


def diff_steps(
    expected_steps: list[Any], actual_steps: list[Any], extra: list[Divergence] | None = None
) -> DiffReport:
    expected = canonical_steps(expected_steps)
    actual = canonical_steps(actual_steps)
    found: list[Divergence] = list(extra or [])
    compared = max(len(expected), len(actual))
    for index in range(compared):
        if index >= len(expected):
            found.append(_structure(index, actual[index]["kind"], None, actual[index]["kind"]))
            continue
        if index >= len(actual):
            found.append(_structure(index, expected[index]["kind"], expected[index]["kind"], None))
            continue
        if expected[index]["kind"] != actual[index]["kind"]:
            found.append(
                _structure(
                    index, expected[index]["kind"], expected[index]["kind"], actual[index]["kind"]
                )
            )
            continue
        _walk(index, expected[index]["kind"], expected[index], actual[index], "", found)
    found.sort(key=lambda item: item.index)
    categories: dict[str, int] = {}
    for item in found:
        categories[item.category] = categories.get(item.category, 0) + 1
    return DiffReport(
        identical=not found,
        compared_steps=compared,
        divergence_count=len(found),
        first_divergence_index=found[0].index if found else None,
        categories=dict(sorted(categories.items())),
        divergences=found[:MAX_LISTED],
        truncated=len(found) > MAX_LISTED,
    )


def _structure(index: int, kind: str, expected: Any, actual: Any) -> Divergence:
    return Divergence(
        index=index,
        step_kind=kind,
        path="kind",
        category="structure",
        severity="high",
        expected=expected,
        actual=actual,
    )
