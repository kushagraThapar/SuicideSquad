"""Validate the .NET traceability map.

Usage:
  python3 tools/dotnet-traceability/validate.py
  python3 tools/dotnet-traceability/validate.py --sdk PATH [--inventory FILE] [--write-owners]

Without --sdk only checks that need no SDK checkout run (structure, IDs,
references between map files). With --sdk the SDK checkout must be at the
pinned commit; L0 coverage of every tracked file, CODEOWNERS and test
identity/line references are then checked against it.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import inventory as inventory_mod  # noqa: E402
import tests_query  # noqa: E402
from tracelib import (  # noqa: E402
    EVIDENCE_LEVELS,
    MAP_ROOT,
    RISK_TIERS,
    component_for,
    load_json,
    owners_for,
    parse_codeowners,
)

BEHAVIOR_REQUIRED = [
    "behavior_id", "lane_ids", "component_ids", "statement", "authority",
    "cosmos_concept_refs", "tests", "gaps",
]
TEST_REQUIRED = [
    "test_id", "file", "line", "kind", "evidence_level", "assertion_summary",
    "ci_jobs",
]
VERIFIED_LEVELS = {"V1", "V2", "E1", "E2", "M"}
_TYPES = {"object": dict, "array": list, "string": str, "integer": int, "boolean": bool, "null": type(None)}


def schema_errors(value, schema: dict, where: str) -> list[str]:
    """Check the JSON Schema subset used by schema/*.schema.json (stdlib only)."""
    import re

    errs: list[str] = []
    typ = schema.get("type")
    if typ:
        typs = typ if isinstance(typ, list) else [typ]
        if not any(isinstance(value, _TYPES[t]) and not (t == "integer" and isinstance(value, bool)) for t in typs):
            return [f"{where}: expected {typ}"]
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errs.append(f"{where}: {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errs.append(f"{where}: {value} > maximum {schema['maximum']}")
    if "const" in schema and value != schema["const"]:
        errs.append(f"{where}: expected {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{where}: {value!r} not in {schema['enum']}")
    if "pattern" in schema and isinstance(value, str) and not re.search(schema["pattern"], value):
        errs.append(f"{where}: {value!r} does not match {schema['pattern']}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                errs.append(f"{where}: missing {key}")
        for key, item in value.items():
            if key in props:
                errs.extend(schema_errors(item, props[key], f"{where}.{key}"))
            elif schema.get("additionalProperties") is False:
                errs.append(f"{where}: unexpected property {key}")
            elif isinstance(schema.get("additionalProperties"), dict):
                errs.extend(schema_errors(item, schema["additionalProperties"], f"{where}.{key}"))
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            errs.extend(schema_errors(item, schema["items"], f"{where}[{i}]"))
    return errs


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


def load_map() -> dict:
    data = {
        "pin": load_json(MAP_ROOT / "pin.json"),
        "components": load_json(MAP_ROOT / "components.json"),
        "jobs": load_json(MAP_ROOT / "ci" / "jobs.json"),
        "flaky": load_json(MAP_ROOT / "ci" / "flaky.json"),
        "risk": load_json(MAP_ROOT / "risk-rules.json"),
        "behaviors": {},
    }
    for path in sorted((MAP_ROOT / "behaviors").glob("*.json")):
        data["behaviors"][path.stem] = load_json(path)
    gc = MAP_ROOT / "gaps" / "gap-classification.json"
    data["gap_classification"] = load_json(gc) if gc.exists() else None
    return data


CLOSURE_CLASSES = {"inmemory", "unit", "real-emulator-or-live", "product-decision"}


def check_gap_classification(m: dict, r: Report, inv: dict | None = None) -> None:
    gc = m["gap_classification"]
    if gc is None:
        return
    pin = m["pin"]["sdk"]["commit"]
    for e in schema_errors(gc, load_json(MAP_ROOT / "schema" / "gap-classification.schema.json"), "gaps/gap-classification"):
        r.error(e)
    if gc.get("sdk_commit") != pin:
        r.error("gaps/gap-classification: sdk_commit != pin")
    behaviors = {b["behavior_id"]: b for lane in m["behaviors"].values() for b in lane["behaviors"]}
    all_ids = [g["gap_id"] for lane in m["behaviors"].values() for b in lane["behaviors"] for g in b.get("gaps", [])]
    for gid in sorted({x for x in all_ids if all_ids.count(x) > 1}):
        r.error(f"{gid}: gap_id recorded more than once in behaviors/*.json")
    recorded = {g["gap_id"]: b["behavior_id"] for lane in m["behaviors"].values()
                for b in lane["behaviors"] for g in b.get("gaps", [])}
    seen: set[str] = set()
    ranks: dict[str, list[int]] = {}
    limitations = {e["id"] for e in gc.get("emulator_limitations", [])}
    for g in gc.get("gaps", []):
        gid = g.get("gap_id", "?")
        if gid in seen:
            r.error(f"{gid}: classified twice")
        seen.add(gid)
        cls, status = g.get("closure_class"), g.get("status")
        be = g.get("branch_evidence")
        if be:
            if be.get("commit") == pin:
                r.error(f"{gid}: branch_evidence commit equals the pin; record pin tests in existing_tests")
            if be.get("coverage") == "partial" and not be.get("remaining"):
                r.error(f"{gid}: partial branch_evidence needs remaining")
            if be.get("coverage") in {"full", "corroborating"} and not any(
                    t.get("evidence_level") == "V2" for t in be.get("tests", [])):
                r.error(f"{gid}: {be.get('coverage')} branch_evidence needs a V2 test")
        if status == "closed-on-branch":
            if not be or be.get("coverage") != "full" or be.get("merged"):
                r.error(f"{gid}: closed-on-branch needs unmerged branch_evidence with coverage full")
            if g.get("rank_in_class") is not None:
                r.error(f"{gid}: closed-on-branch gaps have rank_in_class null")
        for lid in g.get("emulator_limitations", []):
            if lid not in limitations:
                r.error(f"{gid}: unknown emulator limitation {lid}")
        if status == "closed":
            if gid in recorded:
                r.error(f"{gid}: closed gap must be removed from behaviors/*.json gaps")
            if cls is not None:
                r.error(f"{gid}: closed gaps have closure_class null")
            v2 = {t["test_id"] for t in g.get("existing_tests", []) if t.get("evidence_level") == "V2"}
            if not v2:
                r.error(f"{gid}: closed requires an existing V2 test")
            beh = behaviors.get(g.get("behavior_id"))
            if beh is None:
                r.error(f"{gid}: unknown behavior {g.get('behavior_id')}")
            elif not v2 & {t["test_id"] for t in beh["tests"] if t["evidence_level"] in {"V2", "E1", "E2"}}:
                r.error(f"{gid}: closing V2 test is not mapped at V2+ on {g.get('behavior_id')}")
        elif gid not in recorded:
            r.error(f"{gid}: open gap not recorded in behaviors/*.json")
        elif recorded[gid] != g.get("behavior_id"):
            r.error(f"{gid}: behavior_id {g.get('behavior_id')} != {recorded[gid]}")
        if status != "closed":
            if cls not in CLOSURE_CLASSES:
                r.error(f"{gid}: open gap needs closure_class in {sorted(CLOSURE_CLASSES)}")
            if not g.get("proposed_test") and cls != "product-decision":
                r.error(f"{gid}: open {cls} gap needs proposed_test")
            if status == "partially-covered" and not g.get("existing_tests"):
                r.error(f"{gid}: partially-covered needs existing_tests")
        if cls in {"inmemory", "unit"} and status != "closed-on-branch":
            if not isinstance(g.get("rank_in_class"), int):
                r.error(f"{gid}: {cls} gap needs rank_in_class")
            else:
                ranks.setdefault(cls, []).append(g["rank_in_class"])
        elif g.get("rank_in_class") is not None:
            r.error(f"{gid}: rank_in_class only applies to inmemory/unit")
        if cls == "inmemory" and g.get("emulator_limitations"):
            r.error(f"{gid}: inmemory gap is blocked by {g['emulator_limitations']}; reclassify it")
        if cls == "inmemory" and not g.get("required_host_capabilities"):
            r.error(f"{gid}: inmemory gap needs required_host_capabilities")
        if cls == "real-emulator-or-live" and not g.get("blocked_by"):
            r.error(f"{gid}: real-emulator-or-live gap needs blocked_by")
        if inv is not None:
            tests = {t["test_id"]: t for t in inv["tests"]}
            for t in g.get("existing_tests", []):
                found = tests.get(t["test_id"])
                if found is None:
                    r.error(f"{gid}: existing test {t['test_id']} not in inventory")
                    continue
                if (found["file"], found["line"]) != (t["file"], t["line"]):
                    r.error(f"{gid}: {t['test_id']} location != inventory {found['file']}:{found['line']}")
                for ln in t.get("assertion_lines", []):
                    if not (found["line"] <= ln <= found["end_line"]):
                        r.error(f"{gid}: {t['test_id']} assertion line {ln} outside test body")
    for gid in sorted(set(recorded) - seen):
        r.error(f"{gid}: recorded gap not classified")
    for cls, rs in ranks.items():
        if sorted(rs) != list(range(1, len(rs) + 1)):
            r.error(f"{cls}: rank_in_class must be 1..{len(rs)} without gaps or ties")


def check_structure(m: dict, r: Report) -> None:
    pin = m["pin"]["sdk"]["commit"]
    for name in ("components", "jobs", "flaky"):
        if m[name].get("sdk_commit", pin) != pin:
            r.error(f"{name}: sdk_commit {m[name].get('sdk_commit')} != pin {pin}")

    comp_ids = set()
    for comp in m["components"]["components"]:
        cid = comp["component_id"]
        if cid in comp_ids:
            r.error(f"duplicate component {cid}")
        comp_ids.add(cid)
        if comp["base_risk"] not in RISK_TIERS:
            r.error(f"{cid}: bad base_risk {comp['base_risk']}")
        if not comp["path_globs"]:
            r.error(f"{cid}: no path_globs")

    job_ids = {j["job_id"] for j in m["jobs"]["test_jobs"]}
    beh_ids: set[str] = set()
    schema = load_json(MAP_ROOT / "schema" / "behaviors.schema.json")
    for lane_file, lane in m["behaviors"].items():
        for e in schema_errors(lane, schema, f"behaviors/{lane_file}"):
            r.error(e)
        if lane.get("sdk_commit") != pin:
            r.error(f"behaviors/{lane_file}: sdk_commit != pin")
        for b in lane["behaviors"]:
            bid = b.get("behavior_id", "?")
            for key in BEHAVIOR_REQUIRED:
                if key not in b:
                    r.error(f"{bid}: missing {key}")
            if bid in beh_ids:
                r.error(f"duplicate behavior {bid}")
            beh_ids.add(bid)
            for cid in b.get("component_ids", []):
                if cid not in comp_ids:
                    r.error(f"{bid}: unknown component {cid}")
            if not b.get("cosmos_concept_refs") and not b.get("concept_ref_waiver"):
                r.warn(f"{bid}: no cosmos_concept_refs")
            levels = []
            for t in b.get("tests", []):
                for key in TEST_REQUIRED:
                    if key not in t:
                        r.error(f"{bid}/{t.get('test_id', '?')}: missing {key}")
                lvl = t.get("evidence_level")
                if lvl not in EVIDENCE_LEVELS:
                    r.error(f"{bid}/{t.get('test_id')}: bad evidence_level {lvl}")
                levels.append(lvl)
                if lvl in VERIFIED_LEVELS and not t.get("assertion_lines"):
                    r.error(f"{bid}/{t['test_id']}: {lvl} requires assertion_lines")
                if lvl in {"E1", "E2"} and not t.get("run_receipt"):
                    r.error(f"{bid}/{t['test_id']}: {lvl} requires run_receipt")
                elif lvl == "E1" and t["run_receipt"].get("sdk_commit") != pin:
                    r.warn(f"{bid}/{t['test_id']}: E1 receipt is from {t['run_receipt'].get('sdk_commit')}, not the pin; re-run run_receipts.py")
                for cj in t.get("ci_jobs", []):
                    if cj.get("job_id") not in job_ids:
                        r.error(f"{bid}/{t['test_id']}: unknown job {cj.get('job_id')}")
                    if cj.get("selection") not in {"declared-filter-match", "manifest-exact"}:
                        r.error(f"{bid}/{t['test_id']}: ci selection must be declared-filter-match or manifest-exact")
            if not any(lvl in VERIFIED_LEVELS for lvl in levels) and not b.get("gaps"):
                r.error(f"{bid}: no V-level test and no recorded gap")
    for interacting in (
        (b["behavior_id"], other)
        for lane in m["behaviors"].values()
        for b in lane["behaviors"]
        for other in b.get("interacts_with", [])
    ):
        if interacting[1] not in beh_ids:
            r.warn(f"{interacting[0]}: interacts_with unknown {interacting[1]}")

    rule_ids = set()
    for rule in m["risk"]["rules"]:
        if rule["rule_id"] in rule_ids:
            r.error(f"duplicate risk rule {rule['rule_id']}")
        rule_ids.add(rule["rule_id"])
        if rule.get("raise_to") not in RISK_TIERS:
            r.error(f"{rule['rule_id']}: bad raise_to")


def git_files(sdk: Path) -> list[str]:
    out = subprocess.run(
        ["git", "-C", str(sdk), "ls-files"], check=True, capture_output=True, text=True
    ).stdout
    return [line for line in out.splitlines() if line]


def check_sdk(m: dict, r: Report, sdk: Path, inv: dict, write_owners: bool) -> None:
    head = subprocess.run(
        ["git", "-C", str(sdk), "rev-parse", "HEAD"], check=True, capture_output=True, text=True
    ).stdout.strip()
    pin = m["pin"]["sdk"]["commit"]
    if head != pin:
        r.error(f"SDK checkout {head} is not the pin {pin}")
        return

    comps = m["components"]["components"]
    files = git_files(sdk)
    unmapped = []
    per_comp: dict[str, list[str]] = {c["component_id"]: [] for c in comps}
    for path in files:
        comp = component_for(path, comps)
        if comp is None:
            unmapped.append(path)
        else:
            per_comp[comp["component_id"]].append(path)
    for path in unmapped:
        r.error(f"L0 unmapped tracked file: {path}")
    for cid, paths in per_comp.items():
        if not paths:
            r.warn(f"component {cid} matches no tracked file")

    rules = parse_codeowners((sdk / "CODEOWNERS").read_text(encoding="utf-8"))
    changed = False
    for comp in comps:
        owners = sorted({o for p in per_comp[comp["component_id"]] for o in owners_for(p, rules)})
        count = len(per_comp[comp["component_id"]])
        if comp.get("owners") != owners or comp.get("file_count") != count:
            changed = True
            if write_owners:
                comp["owners"] = owners
                comp["file_count"] = count
            else:
                r.error(f"{comp['component_id']}: owners/file_count stale (run --write-owners)")
    if write_owners and changed:
        path = MAP_ROOT / "components.json"
        path.write_text(json.dumps(m["components"], indent=2) + "\n", encoding="utf-8")
        print(f"updated owners/file_count in {path}")

    tests = {t["test_id"]: t for t in inv["tests"]}
    by_fqn = {t["fully_qualified_name"]: t["test_id"] for t in inv["tests"]}
    for job in m["jobs"]["test_jobs"]:
        if job.get("selection_mode") != "manifest-exact":
            continue
        man = job["manifest"]
        src = json.loads((sdk / man["path"]).read_text(encoding="utf-8")).get(man["group"], {})
        actual = set()
        for side in ("host", "shared"):
            for cls, methods in src.get(side, {}).items():
                for meth, n in methods.items():
                    actual.add((by_fqn.get(f"{cls}.{meth}", f"UNRESOLVED:{cls}.{meth}"), side, n))
        snap = {(x["test_id"], x["side"], x["expected_cases"]) for x in man["tests"]}
        if snap != actual:
            r.error(f"{job['job_id']}: manifest snapshot != {man['path']} group {man['group']} "
                    f"(missing {sorted(actual - snap)[:3]}, extra {sorted(snap - actual)[:3]})")
    for lane_file, lane in m["behaviors"].items():
        for b in lane["behaviors"]:
            for t in b["tests"]:
                found = tests.get(t["test_id"])
                if found is None:
                    r.error(f"{b['behavior_id']}: test {t['test_id']} not in inventory")
                    continue
                if found["file"] != t["file"] or found["line"] != t["line"]:
                    r.error(
                        f"{b['behavior_id']}: {t['test_id']} location "
                        f"{t['file']}:{t['line']} != inventory {found['file']}:{found['line']}"
                    )
                if found.get("ignored") and not t.get("ignored"):
                    r.error(f"{b['behavior_id']}: {t['test_id']} is [Ignore]d but not marked ignored")
                expected = {
                    c["job_id"]: c["compiled"] for c in tests_query.skeleton(found, m["jobs"])["ci_jobs"]
                }
                actual = {c["job_id"]: c.get("compiled") for c in t.get("ci_jobs", [])}
                if expected != actual:
                    r.error(f"{b['behavior_id']}: {t['test_id']} ci_jobs {actual} != computed {expected}")
                if found["end_line"] != t.get("end_line"):
                    r.error(f"{b['behavior_id']}: {t['test_id']} end_line != inventory {found['end_line']}")
                for ln in t.get("assertion_lines", []):
                    if not (found["line"] <= ln <= found["end_line"]):
                        r.error(
                            f"{b['behavior_id']}: {t['test_id']} assertion line {ln} outside "
                            f"{found['line']}-{found['end_line']}"
                        )
    for entry in m["flaky"].get("entries", []):
        if entry.get("test_id") and entry["test_id"] not in tests:
            r.error(f"flaky: {entry['test_id']} not in inventory")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sdk", type=Path, help="SDK checkout at the pinned commit")
    ap.add_argument("--inventory", type=Path, help="pre-built inventory JSON (else built from --sdk)")
    ap.add_argument("--write-owners", action="store_true")
    args = ap.parse_args(argv)

    r = Report()
    m = load_map()
    check_structure(m, r)
    inv = None
    if args.sdk:
        inv = load_json(args.inventory) if args.inventory else inventory_mod.build(args.sdk)
        check_sdk(m, r, args.sdk, inv, args.write_owners)
    check_gap_classification(m, r, inv)
    for w in r.warnings:
        print(f"WARN  {w}")
    for e in r.errors:
        print(f"ERROR {e}")
    behaviors = sum(len(lane["behaviors"]) for lane in m["behaviors"].values())
    print(
        f"{len(m['components']['components'])} components, {behaviors} behaviors, "
        f"{len(r.errors)} errors, {len(r.warnings)} warnings"
        + ("" if args.sdk else " (structure only; pass --sdk for coverage and test checks)")
    )
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main())
