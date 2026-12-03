"""Look up a .NET SDK change in the traceability map and compute a review-risk signal.

Usage:
  python3 tools/dotnet-traceability/lookup.py --diff FILE [--base-commit SHA] [--sdk PATH] [--format md|json]
  python3 tools/dotnet-traceability/lookup.py --files PATH [PATH ...] [...]
  python3 tools/dotnet-traceability/lookup.py --pr N [--repo Azure/azure-cosmos-dotnet-v3] [...]

--diff takes a unified diff (git diff / gh pr diff output); --files takes
repository-relative paths (test-weakening detection then needs a diff);
--pr fetches the diff and base commit with gh. --sdk (an SDK clone that
contains both the pin and the base commit) enables the R-PIN-DRIFT check.

The output is a routing signal for human reviewers (low/medium/high plus the
fired rules and evidence), never an approval or merge decision. See
docs/dotnet/traceability/README.md.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tracelib import EVIDENCE_LEVELS, MAP_ROOT, RISK_TIERS, component_for, glob_match, load_json  # noqa: E402

VERIFIED = {"V1", "V2", "E1", "E2", "M"}
STRONG = {"V2", "E1", "E2", "M"}
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
WEAKEN_ADDED = re.compile(r'\[\s*Ignore\b|TestCategory\s*\(\s*"(?:Quarantine|Ignore|Flaky)"')
WEAKEN_REMOVED = re.compile(r"\[\s*(?:Data)?TestMethod\b|\bAssert\.|\.Verify\(|\bAssert\w*\(")


# ---------------------------------------------------------------- input

def parse_diff(text: str) -> dict[str, dict]:
    """Return {path: {"status", "old_path", "events": [(kind, old_line, new_line, text)]}}."""
    files: dict[str, dict] = {}
    cur = None
    old_ln = new_ln = 0
    old_path = None
    for line in text.splitlines():
        if line.startswith("diff --git "):
            cur = None
            old_path = None
            continue
        if line.startswith("--- "):
            old_path = None if line[4:] == "/dev/null" else line[4:].removeprefix("a/")
            continue
        if line.startswith("+++ "):
            new_path = None if line[4:] == "/dev/null" else line[4:].removeprefix("b/")
            path = new_path or old_path
            status = "added" if old_path is None else "deleted" if new_path is None else (
                "renamed" if old_path != new_path else "modified")
            cur = files.setdefault(path, {"status": status, "old_path": old_path, "events": []})
            continue
        m = HUNK.match(line)
        if m:
            old_ln, new_ln = int(m.group(1)), int(m.group(3))
            continue
        if cur is None:
            continue
        if line.startswith("+"):
            cur["events"].append(("+", old_ln, new_ln, line[1:]))
            new_ln += 1
        elif line.startswith("-"):
            cur["events"].append(("-", old_ln, new_ln, line[1:]))
            old_ln += 1
        elif line.startswith(" "):
            old_ln += 1
            new_ln += 1
    return files


def fetch_pr(repo: str, number: int) -> tuple[str, str | None]:
    gh = shutil.which("gh") or "/opt/homebrew/bin/gh"
    diff = subprocess.run([gh, "pr", "diff", str(number), "--repo", repo], check=True,
                          capture_output=True, text=True).stdout
    meta = subprocess.run([gh, "pr", "view", str(number), "--repo", repo, "--json", "baseRefOid"],
                          check=True, capture_output=True, text=True).stdout
    return diff, json.loads(meta).get("baseRefOid")


# ---------------------------------------------------------------- map

def load_map() -> dict:
    gc_path = MAP_ROOT / "gaps" / "gap-classification.json"
    gc = {g["gap_id"]: g for g in load_json(gc_path)["gaps"]} if gc_path.exists() else {}
    keep = ("status", "closure_class", "rank_in_class", "routed_to", "risk_score", "blocked_by", "suspected_product_bug",
            "branch_evidence", "emulator_limitations")
    behaviors = []
    for path in sorted((MAP_ROOT / "behaviors").glob("*.json")):
        lane = load_json(path)
        for b in lane["behaviors"]:
            gaps = [{**g, **{k: gc[g["gap_id"]][k] for k in keep if k in gc.get(g["gap_id"], {})}} for g in b["gaps"]]
            behaviors.append({**b, "gaps": gaps, "_lane_file": path.stem})
    return {
        "pin": load_json(MAP_ROOT / "pin.json"),
        "components": load_json(MAP_ROOT / "components.json"),
        "jobs": load_json(MAP_ROOT / "ci" / "jobs.json"),
        "flaky": load_json(MAP_ROOT / "ci" / "flaky.json"),
        "risk": load_json(MAP_ROOT / "risk-rules.json"),
        "behaviors": behaviors,
    }


def ref_path(ref: str) -> str:
    return re.sub(r":\d+(?:-\d+)?$", "", ref)


def best_level(tests: list[dict]) -> str:
    levels = [t["evidence_level"] for t in tests] or ["none"]
    ranked = [lv for lv in levels if lv in EVIDENCE_LEVELS]
    return max(ranked, key=EVIDENCE_LEVELS.index) if ranked else "none"


def trigger_excluded(path: str, patterns: list[str]) -> bool:
    # Approximation of Azure Pipelines path filters: a pattern without '/'
    # is matched against the file name, otherwise against the full path.
    for pat in patterns:
        target = path.rsplit("/", 1)[-1] if "/" not in pat else path
        if glob_match(pat, target):
            return True
    return False


# ---------------------------------------------------------------- analysis

def analyse(changed: dict[str, dict], m: dict, base_commit: str | None, sdk: Path | None) -> dict:
    comps = m["components"]["components"]
    comp_by_id = {c["component_id"]: c for c in comps}
    rules = {r["rule_id"]: r for r in m["risk"]["rules"]}
    fired: list[dict] = []

    def fire(rule_id: str, detail: str) -> None:
        fired.append({"rule_id": rule_id, "raise_to": rules[rule_id]["raise_to"], "detail": detail})

    # Paths -> components
    files = []
    touched_comp: dict[str, list[str]] = {}
    for path, info in sorted(changed.items()):
        lookup_path = path
        comp = component_for(lookup_path, comps)
        if comp is None and info.get("old_path"):
            comp = component_for(info["old_path"], comps)
        files.append({"path": path, "status": info.get("status", "modified"),
                      "component_id": comp["component_id"] if comp else None})
        if comp is None:
            fire("R-UNMAPPED", path)
            continue
        touched_comp.setdefault(comp["component_id"], []).append(path)
        if comp["kind"] in ("verification", "build"):
            fire("R-VERIFICATION-SURFACE", f"{path} ({comp['component_id']})")
    # Data-driven rules: any rule with path_globs fires for each matching changed path.
    for rule in m["risk"]["rules"]:
        for path in sorted(changed):
            if any(glob_match(g, path) for g in rule.get("path_globs", [])):
                fire(rule["rule_id"], path)
    if touched_comp:
        base_tier = max((comp_by_id[c]["base_risk"] for c in touched_comp), key=RISK_TIERS.index)
    else:
        base_tier = "low"

    # Behaviors touched directly (implementation file in source_refs) or via mapped test files.
    paths = set(changed) | {i["old_path"] for i in changed.values() if i.get("old_path")}
    direct, via_tests, context = [], [], []
    for b in m["behaviors"]:
        src_hits = sorted({ref_path(r) for r in b.get("source_refs", [])} & paths)
        test_hits = sorted({t["file"] for t in b["tests"]} & paths)
        if src_hits:
            direct.append((b, src_hits))
        elif test_hits:
            via_tests.append((b, test_hits))
        elif set(b["component_ids"]) & set(touched_comp):
            context.append(b)

    # Test weakening from diff hunks (old-side line numbers locate the test at the pin).
    mapped_tests: dict[str, list[tuple[dict, dict]]] = {}
    for b in m["behaviors"]:
        for t in b["tests"]:
            mapped_tests.setdefault(t["file"], []).append((b, t))
    weakened = []
    for path, info in changed.items():
        comp = component_for(path, comps)
        if not path.endswith(".cs") or not comp or comp["kind"] != "test":
            continue
        # A removed line whose whitespace-normalized text is re-added in the same file
        # (moved or re-indented) is not weakening; likewise for a re-added [Ignore].
        def norm(s: str) -> str:
            return " ".join(s.split())
        readded = Counter(norm(t) for k, _, _, t in info["events"] if k == "+")
        reremoved = Counter(norm(t) for k, _, _, t in info["events"] if k == "-")
        for kind, old_ln, _new_ln, text in info["events"]:
            hit = (kind == "+" and WEAKEN_ADDED.search(text)) or (kind == "-" and WEAKEN_REMOVED.search(text))
            if not hit:
                continue
            pool = readded if kind == "-" else reremoved
            if pool[norm(text)] > 0:
                pool[norm(text)] -= 1
                continue
            owners = [(b, t) for b, t in mapped_tests.get(info.get("old_path") or path, [])
                      if t["line"] - 3 <= old_ln <= t["end_line"] + 1]
            entry = {"path": path, "line_old": old_ln, "change": kind, "text": text.strip()[:160],
                     "behaviors": sorted({b["behavior_id"] for b, _ in owners}),
                     "tests": sorted({t["test_id"] for _, t in owners})}
            weakened.append(entry)
            if owners:
                fire("R-TEST-WEAKENED", f"{path}:{old_ln} {kind}{entry['text'][:80]} -> {', '.join(entry['behaviors'])}")
            else:
                fire("R-TEST-WEAKENED-UNMAPPED", f"{path}:{old_ln} {kind}{entry['text'][:80]}")

    # Evidence rules on directly touched behaviors.
    flaky = {e["test_id"]: e["statuses"] for e in m["flaky"]["entries"]}
    advisory_jobs = {j["job_id"] for j in m["jobs"]["test_jobs"] if j.get("continue_on_error")}
    behavior_rows = []
    for b, hits in direct + via_tests:
        level = best_level(b["tests"])
        strong = [t for t in b["tests"] if t["evidence_level"] in STRONG and not t.get("ignored")]
        verified = [t for t in b["tests"] if t["evidence_level"] in VERIFIED and not t.get("ignored")]
        is_direct = (b, hits) in direct
        if is_direct:
            if not strong:
                fire("R-INSUFFICIENT-EVIDENCE", f"{b['behavior_id']} best evidence {level}")
            for g in b["gaps"]:
                if g["severity"] == "high":
                    fire("R-HIGH-RISK-GAP", f"{b['behavior_id']} {g['gap_id']}: {g['summary'][:120]}")
            gating = [t for t in verified if any(cj["job_id"] not in advisory_jobs for cj in t["ci_jobs"])]
            if verified and not gating:
                fire("R-NO-PR-JOB", f"{b['behavior_id']}: verified tests run by no non-advisory PR job")
        behavior_rows.append({
            "behavior_id": b["behavior_id"], "title": b["title"], "lane": b["_lane_file"],
            "match": "implementation" if is_direct else "test-file", "matched_paths": hits,
            "best_evidence": level,
            "tests": [{
                "test_id": t["test_id"], "evidence_level": t["evidence_level"], "kind": t["kind"],
                "location": f"{t['file']}:{t['line']}",
                "jobs": [cj["job_id"] + (" (advisory)" if cj["advisory"] else "") for cj in t["ci_jobs"]],
                "status": flaky.get(t["test_id"], []), "ignored": bool(t.get("ignored")),
            } for t in b["tests"]],
            "gaps": b["gaps"],
            "interacts_with": b.get("interacts_with", []),
        })

    product = [c for c in touched_comp if comp_by_id[c]["kind"] == "product"]
    unmapped_product = [c for c in product if not any(c in b["component_ids"] for b in m["behaviors"])]
    for c in unmapped_product:
        fire("R-INSUFFICIENT-EVIDENCE", f"component {c} has no mapped behaviors (L0 only)")
    lanes = sorted({lane for c in product for lane in comp_by_id[c]["lane_ids"]})
    if len(lanes) >= 3:
        fire("R-CROSS-LANE", f"product changes span lanes {', '.join(lanes)}")

    # Pin drift.
    pin = m["pin"]["sdk"]["commit"]
    drift = {"pin": pin, "base_commit": base_commit, "status": "unknown"}
    if base_commit and base_commit == pin:
        drift["status"] = "at-pin"
    elif base_commit and sdk:
        try:
            out = subprocess.run(["git", "-C", str(sdk), "diff", "--name-only", pin, base_commit],
                                 check=True, capture_output=True, text=True).stdout.split()
            stale = sorted({t["file"] for row in behavior_rows for t in
                            next(b for b in m["behaviors"] if b["behavior_id"] == row["behavior_id"])["tests"]}
                           & set(out))
            drift.update(status="drifted" if stale else "base-differs-tests-unchanged",
                         changed_since_pin=len(out), stale_test_files=stale)
            if stale:
                fire("R-PIN-DRIFT", f"{len(stale)} mapped test file(s) changed between pin and base")
        except subprocess.CalledProcessError as exc:
            drift["status"] = f"unknown (git: {exc.stderr.strip()[:120]})"
    elif base_commit:
        drift["status"] = "base-differs (pass --sdk to check mapped test files)"

    tier = base_tier
    for f in fired:
        if RISK_TIERS.index(f["raise_to"]) > RISK_TIERS.index(tier):
            tier = f["raise_to"]

    excluded = [f["path"] for f in files if trigger_excluded(f["path"], m["jobs"]["trigger"]["path_exclude"])]
    notes = []
    if files and len(excluded) == len(files):
        notes.append("All changed paths match the PR pipeline path_exclude; no PR CI evidence is expected.")
    if any(c.startswith("core.") for c in touched_comp):
        notes.append("Encryption/Encryption.Custom PR unit tasks build against the published SDK package "
                     "(SdkProjectRef=false); they do not exercise core source changes.")
    notes.append("Declared job matches mean the CI filter selects the test; execution and required status are unknown.")

    return {
        "kind": "dotnet-traceability-lookup",
        "map_pin": pin,
        "tier": tier,
        "base_tier_from_components": base_tier,
        "semantics": m["risk"]["output_semantics"],
        "fired_rules": fired,
        "files": files,
        "components": [{
            "component_id": c, "kind": comp_by_id[c]["kind"], "base_risk": comp_by_id[c]["base_risk"],
            "lane_ids": comp_by_id[c]["lane_ids"], "owners": comp_by_id[c].get("owners", []),
            "design_doc_refs": comp_by_id[c].get("design_doc_refs", []), "paths": p,
        } for c, p in sorted(touched_comp.items())],
        "behaviors": behavior_rows,
        "context_behaviors": [{"behavior_id": b["behavior_id"], "title": b["title"],
                               "best_evidence": best_level(b["tests"])} for b in context],
        "test_weakening": weakened,
        "pin_drift": drift,
        "notes": notes,
    }


# ---------------------------------------------------------------- output

def to_markdown(r: dict) -> str:
    out = [f"## .NET traceability lookup: **{r['tier'].upper()}** review risk", "",
           f"_{r['semantics']}_", "",
           f"Map pin `{r['map_pin'][:12]}`; base `{(r['pin_drift']['base_commit'] or 'unknown')[:12]}` "
           f"({r['pin_drift']['status']}). Component base tier: {r['base_tier_from_components']}.", ""]
    if r["fired_rules"]:
        out += ["### Fired rules", "", "| Rule | Raises to | Detail |", "|---|---|---|"]
        out += [f"| {f['rule_id']} | {f['raise_to']} | {f['detail'].replace('|', '&#124;')} |" for f in r["fired_rules"]]
        out.append("")
    out += ["### Components", "", "| Component | Kind | Base risk | Lanes | Files |", "|---|---|---|---|---|"]
    out += [f"| {c['component_id']} | {c['kind']} | {c['base_risk']} | {', '.join(c['lane_ids'])} | {len(c['paths'])} |"
            for c in r["components"]]
    unm = [f["path"] for f in r["files"] if not f["component_id"]]
    if unm:
        out += ["", "Unmapped: " + ", ".join(f"`{p}`" for p in unm)]
    out.append("")
    if r["behaviors"]:
        out += ["### Touched behaviors", ""]
        for b in r["behaviors"]:
            out.append(f"- **{b['behavior_id']}** {b['title']} ({b['lane']}; matched by {b['match']}; "
                       f"best evidence {b['best_evidence']})")
            for t in b["tests"]:
                flags = (" IGNORED" if t["ignored"] else "") + (f" [{', '.join(t['status'])}]" if t["status"] else "")
                out.append(f"  - {t['evidence_level']} `{t['test_id'].split('::')[-1]}` "
                           f"({t['kind']}; jobs: {', '.join(t['jobs']) or 'none'}){flags}")
            for g in b["gaps"]:
                cls = f"; closes via {g['closure_class']}" if g.get("closure_class") else ""
                cls += f" #{g['rank_in_class']}" if g.get("rank_in_class") else ""
                cls += f", risk {g['risk_score']}" if g.get("risk_score") else ""
                cls += f", routed to {g['routed_to']}" if g.get("routed_to") else ""
                cls += ", suspected product bug" if g.get("suspected_product_bug") else ""
                be = g.get("branch_evidence")
                cls += (f", {be['coverage']} on unmerged SDK branch {be['branch']}@{be['commit'][:8]} (not coverage at the pin)"
                        if be else "")
                cls += f", in-memory blocked by {', '.join(g['emulator_limitations'])}" if g.get("emulator_limitations") else ""
                out.append(f"  - gap {g['gap_id']} ({g['severity']}{cls}): {g['summary']}")
        out.append("")
    else:
        out += ["No mapped behavior is touched directly; see context behaviors and L0 components.", ""]
    if r["context_behaviors"]:
        out += ["### Context behaviors in touched components", ""]
        out += [f"- {b['behavior_id']} {b['title']} (best {b['best_evidence']})" for b in r["context_behaviors"]]
        out.append("")
    if r["test_weakening"]:
        out += ["### Possible test weakening", ""]
        out += [f"- `{w['path']}:{w['line_old']}` {w['change']} `{w['text']}`"
                + (f" -> {', '.join(w['behaviors'])}" if w["behaviors"] else " (unmapped test)")
                for w in r["test_weakening"]]
        out.append("")
    out += ["### Notes", ""] + [f"- {n}" for n in r["notes"]]
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--diff", type=Path)
    src.add_argument("--files", nargs="+")
    src.add_argument("--pr", type=int)
    ap.add_argument("--repo", default="Azure/azure-cosmos-dotnet-v3")
    ap.add_argument("--base-commit")
    ap.add_argument("--sdk", type=Path)
    ap.add_argument("--format", choices=["md", "json"], default="md")
    args = ap.parse_args(argv)

    base = args.base_commit
    if args.pr:
        text, pr_base = fetch_pr(args.repo, args.pr)
        changed = parse_diff(text)
        base = base or pr_base
    elif args.diff:
        changed = parse_diff(args.diff.read_text(encoding="utf-8"))
    else:
        changed = {p: {"status": "modified", "old_path": None, "events": []} for p in args.files}
    result = analyse(changed, load_map(), base, args.sdk)
    print(json.dumps(result, indent=2) if args.format == "json" else to_markdown(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
