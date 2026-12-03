"""Shared helpers for the .NET traceability map (Python 3.12 stdlib only)."""

from __future__ import annotations

import functools
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MAP_ROOT = REPO_ROOT / "docs" / "dotnet" / "traceability"

EVIDENCE_LEVELS = ["I0", "I1", "V1", "V2", "E1", "E2", "M"]
RISK_TIERS = ["low", "medium", "high"]


def load_json(path: Path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


@functools.lru_cache(maxsize=None)
def glob_regex(pattern: str) -> re.Pattern[str]:
    """Translate a map path glob to a regex.

    Semantics: paths are repository-relative with '/' separators;
    '**/' matches zero or more whole directories, a trailing '**' matches
    everything below, '*' matches within one segment and '?' one character.
    """
    out = []
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:[^/]+/)*")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def glob_match(pattern: str, path: str) -> bool:
    return glob_regex(pattern).match(path) is not None


def component_for(path: str, components: list[dict]) -> dict | None:
    """First component (in file order) whose globs match and excludes do not."""
    for component in components:
        if any(glob_match(g, path) for g in component.get("excludes", [])):
            continue
        if any(glob_match(g, path) for g in component["path_globs"]):
            return component
    return None


def parse_codeowners(text: str) -> list[tuple[str, list[str]]]:
    rules = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        rules.append((parts[0], parts[1:]))
    return rules


def _codeowners_regex(pattern: str) -> re.Pattern[str]:
    anchored = pattern.startswith("/") or "/" in pattern.rstrip("/")
    body = pattern.strip("/")
    regex = glob_regex(body).pattern[: -len(r"\Z")]
    prefix = "" if anchored else "(?:.*/)?"
    # A directory or file pattern also matches everything beneath it.
    return re.compile(prefix + regex + r"(?:/.*)?\Z")


def owners_for(path: str, rules: list[tuple[str, list[str]]]) -> list[str]:
    """GitHub CODEOWNERS semantics: the last matching rule wins."""
    owners: list[str] = []
    for pattern, rule_owners in rules:
        if pattern == "*" or _codeowners_regex(pattern).match(path):
            owners = rule_owners
    return owners
