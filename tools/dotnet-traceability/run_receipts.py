"""Run mapped V2 unit tests locally and record E1 run receipts.

Usage:
  python3 tools/dotnet-traceability/run_receipts.py --sdk PATH --inventory FILE [--dry-run]

Only V2 entries of kind "unit" (Microsoft.Azure.Cosmos.Tests) are run; emulator,
live and companion-package tests need infrastructure this tool does not
provision. A V2 entry becomes E1 only when every executed row of that test
passed; failures and not-found tests stay V2 and are reported. The SDK checkout
must be at the pin and already built (dotnet build -c Release -f net6.0).
Receipts record the local runtime because it may differ from CI.
After a re-pin, E1 entries whose receipt names another commit are re-run too:
a pass refreshes the receipt; a failure or missing test demotes the entry to V2
and removes the stale receipt.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from tracelib import MAP_ROOT, load_json  # noqa: E402

PROJECT = "Microsoft.Azure.Cosmos/tests/Microsoft.Azure.Cosmos.Tests/Microsoft.Azure.Cosmos.Tests.csproj"
NS = {"t": "http://microsoft.com/schemas/VisualStudio/TeamTest/2010"}


def run(cmd: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sdk", type=Path, required=True)
    ap.add_argument("--inventory", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    pin = load_json(MAP_ROOT / "pin.json")["sdk"]["commit"]
    head = run(["git", "rev-parse", "HEAD"], args.sdk).stdout.strip()
    if head != pin:
        print(f"SDK checkout {head} != pin {pin}", file=sys.stderr)
        return 2
    inv = {t["test_id"]: t for t in load_json(args.inventory)["tests"]}

    lane_files = sorted((MAP_ROOT / "behaviors").glob("*.json"))
    targets: dict[str, str] = {}
    for path in lane_files:
        for b in load_json(path)["behaviors"]:
            for t in b["tests"]:
                stale = t["evidence_level"] == "E1" and t.get("run_receipt", {}).get("sdk_commit") != pin
                if (t["evidence_level"] == "V2" or stale) and t["kind"] == "unit" and not t.get("ignored") and t["ci_jobs"]:
                    targets[t["test_id"]] = inv[t["test_id"]]["fully_qualified_name"]
    print(f"{len(targets)} V2 or stale-E1 unit tests to run")
    if args.dry_run or not targets:
        for tid in sorted(targets):
            print(" ", tid)
        return 0

    env = dict(os.environ, DOTNET_ROLL_FORWARD="Major")
    sdk_ver = run(["dotnet", "--version"], args.sdk).stdout.strip()
    runtimes = [ln.split()[1] for ln in run(["dotnet", "--list-runtimes"], args.sdk).stdout.splitlines()
                if ln.startswith("Microsoft.NETCore.App ")]
    runtime_note = (f"dotnet SDK {sdk_ver}; net6.0 test assembly run with DOTNET_ROLL_FORWARD=Major on "
                    f"Microsoft.NETCore.App {runtimes[-1] if runtimes else '?'} ({sys.platform}); "
                    "CI runs net6.0 on hosted Windows")
    outcomes: dict[str, list[str]] = {}
    fqns = sorted(set(targets.values()))
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(0, len(fqns), 25):
            chunk = fqns[i:i + 25]
            flt = "|".join(f"FullyQualifiedName={f}" for f in chunk)
            trx = f"r{i}.trx"
            proc = run(["dotnet", "test", PROJECT, "-c", "Release", "-f", "net6.0", "--no-build",
                        "--filter", flt, "--logger", f"trx;LogFileName={trx}", "--results-directory", tmp,
                        "-nologo"], args.sdk, env)
            trx_path = Path(tmp) / trx
            if not trx_path.exists():
                print(proc.stdout[-2000:], proc.stderr[-2000:], file=sys.stderr)
                return 1
            root = ET.parse(trx_path).getroot()
            names = {d.get("id"): d.find("t:TestMethod", NS) for d in root.iterfind(".//t:UnitTest", NS)}
            for res in root.iterfind(".//t:UnitTestResult", NS):
                tm = names[res.get("testId")]
                fqn = f"{tm.get('className').split(',')[0]}.{tm.get('name')}"
                outcomes.setdefault(fqn, []).append(res.get("outcome"))
            print(f"chunk {i // 25 + 1}: {len(chunk)} tests, exit {proc.returncode}")

    today = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
    promoted, failed, missing, demoted = 0, [], [], []
    for path in lane_files:
        lane = load_json(path)
        for b in lane["behaviors"]:
            for t in b["tests"]:
                fqn = targets.get(t["test_id"])
                stale = t["evidence_level"] == "E1" and t.get("run_receipt", {}).get("sdk_commit") != pin
                if not fqn or not (t["evidence_level"] == "V2" or stale):
                    continue
                rows = outcomes.get(fqn)
                bad = None
                if not rows:
                    missing.append(t["test_id"])
                    bad = "not found"
                elif any(o != "Passed" for o in rows):
                    failed.append(f"{t['test_id']} {rows}")
                    bad = "failed"
                if bad:
                    if stale:
                        t["evidence_level"] = "V2"
                        t.pop("run_receipt", None)
                        demoted.append(f"{t['test_id']} ({bad})")
                    continue
                t["evidence_level"] = "E1"
                t["run_receipt"] = {
                    "command": f"dotnet test {PROJECT} -c Release -f net6.0 --filter FullyQualifiedName={fqn}",
                    "result": f"passed ({len(rows)} row{'s' if len(rows) != 1 else ''})",
                    "sdk_commit": pin,
                    "dotnet_sdk": runtime_note,
                    "date": today,
                }
                promoted += 1
        path.write_text(json.dumps(lane, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"E1 receipts written {promoted}; failed {len(failed)}; not found {len(missing)}; demoted {len(demoted)}")
    for d in demoted:
        print("DEMOTED", d)
    for f in failed:
        print("FAILED", f)
    for m in missing:
        print("NOT FOUND", m)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
