"""Evaluate advisory merge risk; no network, candidate execution or GitHub writes."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "dotnet-traceability"))
from lookup import analyse, load_map, parse_diff  # noqa: E402
from validate import schema_errors  # noqa: E402

VERSION = "0.1.0"
SDKS = ("dotnet", "java", "python", "go", "rust", "javascript")
ROLES = ("correctness", "preservation", "test_challenge")
PROOFS = ("unit", "service", "independent_challenge", "repository_policy", "qualified_scope")
PROTECTED = re.compile(
    r"(^|/)(\.github|eng|pipelines|assurance|traceability|pr-review|openspec)(/|$)"
    r"|(?:\.csproj|\.props|\.targets|\.ya?ml)$|baseline|codeowners|agents\.md",
    re.IGNORECASE,
)


def schema(name: str) -> dict:
    """Expand local definitions for the existing stdlib schema-subset validator."""
    def expand(node, document):
        if isinstance(node, dict):
            if "$ref" in node:
                filename, _, fragment = node["$ref"].partition("#")
                target_doc = read(filename) if filename else document
                target = target_doc
                for part in fragment.lstrip("/").split("/"):
                    target = target[part]
                return expand(target, target_doc)
            return {k: expand(v, document) for k, v in node.items() if k != "$defs"}
        if isinstance(node, list):
            return [expand(v, document) for v in node]
        return node

    def read(filename):
        if filename not in ("review.schema.json", "report.schema.json"):
            raise ValueError(f"Unknown schema reference: {filename}")
        return json.loads((ROOT / "docs" / "pr-review" / filename).read_text())

    doc = read(name)
    return expand(doc, doc)


def package_digest() -> str:
    digest = hashlib.sha256()
    files = [
        path for directory in (ROOT / ".github" / "agents", ROOT / ".github" / "skills" / "merge-risk",
                               ROOT / "docs" / "pr-review", ROOT / "tools" / "pr-review")
        for path in directory.rglob("*") if path.suffix in (".md", ".py", ".json")
    ]
    for path in sorted(files):
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def map_digest() -> str:
    root = ROOT / "docs" / "dotnet" / "traceability"
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.json")):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def validate_review(review: dict) -> None:
    errors = schema_errors(review, schema("review.schema.json"), "review")
    if errors:
        raise ValueError("\n".join(errors))
    paths = [f["path"] for f in review["files"]]
    if not paths or len(paths) != len(set(paths)):
        raise ValueError("review.files: require nonempty, unique paths")
    for file in review["files"]:
        for path in (file["path"], file["previous_path"]):
            if path is not None and (
                not path or path.startswith("/") or "\\" in path
                or ".." in PurePosixPath(path).parts or any(ord(c) < 32 for c in path)
            ):
                raise ValueError(f"review.files: unsafe repository-relative path {path!r}")
    for key in ("roles", "findings", "peers"):
        field = {"roles": "run_id", "findings": "id", "peers": "sdk"}[key]
        ids = [row[field] for row in review[key]]
        if len(ids) != len(set(ids)):
            raise ValueError(f"review.{key}: duplicate {field}")
    for finding in review["findings"]:
        if not finding["source_ids"]:
            raise ValueError(f"finding {finding['id']}: missing source provenance")
        if finding["severity"] in ("blocker", "major") and not finding["required"]:
            raise ValueError(f"finding {finding['id']}: blocker/major cannot be optional")
        if finding["required"] and not finding["evidence"]:
            raise ValueError(f"finding {finding['id']}: required finding has no evidence")


def bound(row: dict, review: dict) -> bool:
    return all(row[k] == review[k] for k in (
        "base_sha", "head_sha", "candidate_sha", "package_digest", "map_digest",
    ))


def evaluate(review: dict) -> dict:
    validate_review(review)
    parsed = parse_diff(review["diff"])
    changed = {}
    reasons = []
    gaps = list(review["context_gaps"])
    for file in review["files"]:
        path = file["path"]
        changed[path] = {
            "status": "deleted" if file["status"] == "removed" else file["status"],
            "old_path": file["previous_path"],
            "events": parsed.get(path, {}).get("events", []),
        }
        events = changed[path]["events"]
        if (sum(e[0] == "+" for e in events) != file["additions"]
                or sum(e[0] == "-" for e in events) != file["deletions"]):
            gaps.append(f"Diff line counts do not match authoritative file metadata: {path}")
        if file["status"] in ("removed", "renamed", "copied"):
            reasons.append(f"Path identity change requires reconciliation: {path}")
    if set(parsed) != set(changed) or not review["diff_complete"]:
        gaps.append("Diff is incomplete, binary, or does not cover the authoritative changed-file list.")
    if review["repository"].lower() == "azure/azure-cosmos-dotnet-v3":
        trace = analyse(changed, load_map(), review["base_sha"], None)
    else:
        trace = {
            "tier": "high", "files": [{"path": p, "component_id": None} for p in changed],
            "components": [], "behaviors": [], "fired_rules": [],
            "pin_drift": {"status": "unknown"},
            "notes": ["No traceability adapter for this repository; no .NET map was applied."],
        }
    protected = [p for f in review["files"] for p in (f["path"], f["previous_path"])
                 if p and PROTECTED.search(p)]
    tier = "high" if protected else trace["tier"]
    if tier != "low":
        reasons.append(f"Review risk is {tier}, not low.")
    if protected:
        reasons.append("Protected policy/build/verification surface: " + ", ".join(sorted(set(protected))))
    if trace["pin_drift"]["status"] != "at-pin":
        gaps.append("Traceability map freshness is unverified for this PR base.")
    if review["map_digest"] != map_digest():
        gaps.append("Traceability map digest changed since intake.")
    if review["package_digest"] != package_digest():
        gaps.append("Review package digest changed since intake.")
    if review["package_revision"] == "unknown":
        gaps.append("Review package revision is unknown.")
    if review["state"] != "OPEN" or review["draft"] or review["mergeable"] != "MERGEABLE":
        reasons.append("PR is not open, non-draft and known mergeable.")
    if review["candidate_sha"] is None:
        gaps.append("Actual merge-candidate identity is unknown; head SHA is not a substitute.")
    actors = set()
    for role in ROLES:
        rows = [r for r in review["roles"] if r["role"] == role]
        if len(rows) != 1:
            gaps.append(f"Require exactly one independent {role} judgment.")
    for row in review["roles"]:
        actor = row["actor"].strip().casefold()
        if actor in actors or actor == review["author"].strip().casefold():
            gaps.append(f"Reviewer identity is not independent: {row['role']}.")
        actors.add(actor)
        if not bound(row, review):
            gaps.append(f"Stale candidate binding: {row['role']}.")
        if row["verdict"] != "pass":
            reasons.append(f"{row['role']} verdict: {row['verdict']}.")
        if not row["evidence"] or not row["edge_cases_probed"]:
            gaps.append(f"Missing affirmative evidence/edge-case challenge: {row['role']}.")
        gaps.extend(f"{row['role']}: {gap}" for gap in row["context_gaps"])
    for name in PROOFS:
        proof = review["proofs"][name]
        if proof["status"] != "verified" or not proof["evidence"] or not bound(proof, review):
            gaps.append(f"Missing, failed or stale {name} proof for the actual candidate.")
    peers = {p["sdk"]: p for p in review["peers"]}
    for sdk in SDKS:
        peer = peers.get(sdk)
        if peer is None or peer["disposition"] == "unverified" or not peer["evidence"]:
            gaps.append(f"Cross-SDK applicability/compatibility unverified: {sdk}.")
    required = [f for f in review["findings"] if f["required"]]
    reasons.extend(f"Unresolved required finding: {f['id']}: {f['message']}" for f in required)
    gaps = list(dict.fromkeys(gaps))
    verdicts = {r["verdict"] for r in review["roles"]}
    outcome = (
        "needs_contract_decision" if "needs_contract_decision" in verdicts else
        "changes_required" if required or "changes_required" in verdicts else
        "blocked" if reasons or gaps else "eligible"
    )
    result = {
        "schema_version": VERSION, "mode": "shadow", "authorization": "none",
        "snapshot": {k: review[k] for k in (
            "repository", "pr", "url", "observed_at", "package_revision", "package_digest", "map_digest",
            "base_sha", "head_sha", "candidate_sha",
        )},
        "traceability": trace, "roles": review["roles"], "findings": review["findings"],
        "peers": review["peers"], "proofs": review["proofs"], "context_gaps": gaps,
        "merge_risk": {
            "tier": tier, "outcome": outcome,
            "recommendation": "ai_only_eligible" if outcome == "eligible" else "human_review_required",
            "reasons": reasons + gaps or ["Low mapped risk and all supplied candidate-bound obligations pass; advisory only."],
        },
    }
    errors = schema_errors(result, schema("report.schema.json"), "report")
    if errors:
        raise ValueError("\n".join(errors))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = evaluate(json.loads(args.input.read_text()))
    except (ValueError, OSError) as exc:
        print(f"Review evaluation failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
