"""Query the test inventory and emit map-ready test entries.

Usage:
  python3 tools/dotnet-traceability/tests_query.py --inventory FILE --grep REGEX
  python3 tools/dotnet-traceability/tests_query.py --inventory FILE --test-id ID [--json]

--grep matches test_id case-insensitively. --json prints a skeleton test entry
(location, categories, kind and declared PR job matches) for behaviors/*.json;
evidence_level, assertion_lines and assertion_summary must still be filled in
by reading the test body.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ci_filter import job_selection  # noqa: E402
from tracelib import MAP_ROOT, load_json  # noqa: E402

KIND_BY_PROJECT = {
    "Microsoft.Azure.Cosmos.Tests": "unit",
    "Microsoft.Azure.Cosmos.EmulatorTests": "emulator",
    "Microsoft.Azure.Cosmos.InMemoryEmulatorTests": "in-memory-emulator",
    "FaultInjectionTests": "fault-injection",
    "Microsoft.Azure.Cosmos.Encryption.Tests": "encryption-unit",
    "Microsoft.Azure.Cosmos.Encryption.EmulatorTests": "encryption-emulator",
    "Microsoft.Azure.Cosmos.Encryption.Custom.Tests": "encryption-custom-unit",
    "Microsoft.Azure.Cosmos.Encryption.Custom.EmulatorTests": "encryption-custom-emulator",
}


def skeleton(test: dict, jobs: dict) -> dict:
    ka = jobs.get("symbols_known_absent_in_test_jobs", {}).get("symbols", [])
    ci = []
    for job in jobs["test_jobs"]:
        state = job_selection(test, job, ka)
        if state == "not-selected":
            continue
        ci.append({
            "job_id": job["job_id"],
            "selection": "manifest-exact" if job.get("selection_mode") == "manifest-exact" else "declared-filter-match",
            "compiled": "yes" if state == "selected" else "unknown",
            "advisory": bool(job.get("continue_on_error")),
            "execution": "unknown",
            "required": "unknown",
        })
    entry = {
        "test_id": test["test_id"],
        "file": test["file"],
        "line": test["line"],
        "end_line": test["end_line"],
        "kind": KIND_BY_PROJECT.get(test["project"], "other"),
        "categories": test["categories"],
        "evidence_level": "I0",
        "assertion_lines": [],
        "assertion_summary": "",
        "ci_jobs": ci,
    }
    if test.get("ignored"):
        entry["ignored"] = True
    if test.get("preprocessor_guards"):
        entry["preprocessor_guards"] = test["preprocessor_guards"]
    if test.get("data_rows") or test.get("dynamic_data"):
        entry["data_driven"] = True
    return entry


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inventory", type=Path, required=True)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--grep")
    group.add_argument("--test-id")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    inv = load_json(args.inventory)
    jobs = load_json(MAP_ROOT / "ci" / "jobs.json")
    if args.test_id:
        hits = [t for t in inv["tests"] if t["test_id"] == args.test_id]
    else:
        rx = re.compile(args.grep, re.I)
        hits = [t for t in inv["tests"] if rx.search(t["test_id"])]
    for t in hits:
        if args.json:
            print(json.dumps(skeleton(t, jobs), indent=2))
        else:
            sel = [c["job_id"] for c in skeleton(t, jobs)["ci_jobs"]]
            flags = " IGNORED" if t.get("ignored") else ""
            print(f"{t['test_id']}  {t['file']}:{t['line']}-{t['end_line']}  "
                  f"[{','.join(t['categories'])}]{flags}  jobs={','.join(sel) or 'NONE'}")
    if not hits:
        print("no match", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
