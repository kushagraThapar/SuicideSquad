"""Collect one read-only, revision-checked PR snapshot; never execute candidate code."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from evaluate import PROOFS, ROOT, SDKS, VERSION, evaluate, map_digest, package_digest

MAX_FILES = 300
MAX_DIFF_BYTES = 2_000_000
META_FIELDS = "number,url,title,body,author,state,isDraft,mergeable,baseRefOid,headRefOid,changedFiles,statusCheckRollup,reviewDecision"


def read_gh(gh: str, *args: str) -> str:
    return subprocess.run(
        [gh, *args], check=True, capture_output=True, text=True, timeout=90,
        env={**os.environ, "GH_PAGER": "cat", "GH_PROMPT_DISABLED": "1"},
    ).stdout


def collect(gh: str, repo: str, pr: int, output: Path) -> dict:
    if output.exists():
        raise ValueError("Output directory already exists; preserve the earlier run.")
    meta = json.loads(read_gh(gh, "pr", "view", str(pr), "--repo", repo, "--json", META_FIELDS))
    if meta["state"] != "OPEN":
        raise ValueError("Shadow sampling requires a currently open PR.")
    if not 0 < meta["changedFiles"] <= MAX_FILES:
        raise ValueError(f"Changed-file count outside bounded sample (1..{MAX_FILES}).")
    files = json.loads(read_gh(
        gh, "api", "--paginate", "--slurp",
        f"repos/{repo}/pulls/{pr}/files?per_page=100",
    ))
    files = [file for page in files for file in page]
    if len(files) != meta["changedFiles"]:
        raise ValueError("Changed-file enumeration is incomplete.")
    diff = read_gh(gh, "pr", "diff", str(pr), "--repo", repo)
    if len(diff.encode()) > MAX_DIFF_BYTES:
        raise ValueError(f"Diff exceeds {MAX_DIFF_BYTES} byte sample budget.")
    after = json.loads(read_gh(
        gh, "pr", "view", str(pr), "--repo", repo, "--json",
        "baseRefOid,headRefOid,state,isDraft",
    ))
    if any(meta[k] != after[k] for k in after):
        raise ValueError("PR base/head/state changed while collecting; discard this run.")
    revision = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "HEAD"], check=True,
        capture_output=True, text=True, timeout=10,
    ).stdout.strip()
    package_hash, map_hash = package_digest(), map_digest()
    review = {
        "schema_version": VERSION, "repository": repo, "pr": pr, "url": meta["url"],
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "package_revision": revision, "package_digest": package_hash, "map_digest": map_hash,
        "base_sha": meta["baseRefOid"], "head_sha": meta["headRefOid"],
        "candidate_sha": None, "author": meta["author"]["login"], "state": meta["state"],
        "draft": meta["isDraft"], "mergeable": meta["mergeable"],
        "files": [{"path": f["filename"], "previous_path": f.get("previous_filename"),
                   "status": f["status"], "additions": f["additions"],
                   "deletions": f["deletions"]} for f in files],
        "diff": diff, "diff_complete": True,
        "context_gaps": [
            "Collector-only intake: independent semantic review not yet performed.",
            "Actual CI receipts, repo/org protections and qualified scope have not been verified.",
        ],
        "roles": [], "findings": [],
        "peers": [{"sdk": sdk, "disposition": "unverified",
                   "reason": "Not inspected during collection.", "evidence": []} for sdk in SDKS],
        "proofs": {name: {
            "status": "unknown", "base_sha": meta["baseRefOid"], "head_sha": meta["headRefOid"],
            "candidate_sha": None, "evidence": [],
            "package_digest": package_hash, "map_digest": map_hash,
        } for name in PROOFS},
    }
    report = evaluate(review)
    output.mkdir(parents=True, exist_ok=False)
    for name, value in (("metadata.json", meta), ("files.json", files),
                        ("review.json", review), ("report.json", report)):
        (output / name).write_text(json.dumps(value, indent=2) + "\n")
    (output / "diff.patch").write_text(diff)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--gh", default="gh")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", args.repo) or args.pr < 1:
        parser.error("Expected owner/repo and a positive PR number.")
    try:
        report = collect(args.gh, args.repo, args.pr, args.output)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        detail = exc.stderr if isinstance(exc, subprocess.CalledProcessError) else str(exc)
        print(f"Shadow collection failed: {detail}", file=sys.stderr)
        return 2
    print(json.dumps({"directory": str(args.output), **report["merge_risk"]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
