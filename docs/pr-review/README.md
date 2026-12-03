# Portable PR review package 0.1.0

**Status: implemented advisory prototype, not an autonomous approval/merge gate.**
Contracts and prompts stay in SuicideSquad; SDK source/tests and test-running
instructions stay in the SDK, per the [current ownership direction](../README.md).
Shadow artifacts for this increment stay in session storage, never in this repo.
See [.NET governance](../dotnet/design-handoff.md#8-independent-review-merge-governance-and-safety)
(D-06/D-07/D-11) and [contribution rules](../../CONTRIBUTING.md).

## Scope and acceptance

This slice supplies versioned repo-portable Router/specialist definitions and a
merge-risk skill, a strict structured JSON contract, a read-only snapshot
collector, and a deterministic advisory evaluator over the existing
[traceability map](../dotnet/traceability/README.md). Observable acceptance:
no personal-home dependency; changed-file/component/risk/test/gap output;
explicit conditional AI-only versus human recommendation with reasons;
fail-closed missing/stale/independence/proof cases; positive and negative tests;
bounded read-only open-PR shadows. No SDK code/config edits, candidate execution,
GitHub comments/reviews/approvals/labels, merge actions or policy activation.

## Use

Keep a pinned SuicideSquad checkout available alongside the target repository.
Copy the five `.github/agents/*.agent.md` files and
`.github/skills/merge-risk/` only through a separately authorized target PR;
provide the package checkout location in each invocation. Do not overwrite
existing agents/instructions. Consult that host's agent/skill discovery and
tool-permission configuration; these definitions are not an execution engine.
The portable Router replaces personal-path dependencies with this contract.
The Python tools currently require the package's existing .NET traceability
tools/map, not just the copied prompts. Python 3.12 standard library only.

```sh
# Read-only GitHub collection, stable base/head check, no target checkout needed:
python3 tools/pr-review/shadow.py --repo Azure/azure-cosmos-dotnet-v3 --pr 6241 \
  --output /absolute/session/files/pr-6241 --gh /opt/homebrew/bin/gh
# Dispatch the Router with that directory, this package path, and a finite budget.
# It augments review.json with independently sourced roles/findings/proof.
python3 tools/pr-review/evaluate.py --input /absolute/session/files/pr-6241/review.json
python3 -m unittest discover -s tools/pr-review -p 'test_*.py'
```

The collector creates a *new* directory and never overwrites an earlier run.
It bounds reads with timeouts, file/patch caps and checks open state and base/head
twice; races fail rather than retrying a different revision into one report.
Use `--gh` for a known working CLI; authentication errors propagate. It writes
raw `metadata.json`, `files.json`, `diff.patch`, schema-shaped `review.json` and
evaluated `report.json`. With no dispatched roles, the report is blocked, never
a completed semantic review. A user-supplied output path must be session storage
for this assignment. No candidate commands, hooks or artifacts are executed.

`review.schema.json` is the input contract; `report.schema.json` is output.
The validator expands local schema references and reuses the traceability validator's documented JSON Schema subset
(type, required, additionalProperties, enum, const, pattern, minimum, items).
Semantic checks add candidate binding, distinct identities, peer coverage,
nonempty evidence, path safety and coherent file/diff coverage. Invalid input
exits nonzero on stderr and emits no success report. Stable finding IDs retain
source provenance and required/optional disposition. No prose-to-approval
fallback. The output includes the full existing map result, including branch-only
closures, declared/advisory jobs, possible test weakening and context behaviors.

## Decision semantics

Risk only increases: existing component/rule risk plus protected prompt,
assurance, baseline, build and policy surfaces. Unmapped paths, rename/delete,
incomplete patches and stale/unknown map evidence require human review. Generic
repositories remain unmapped/high rather than accidentally using the .NET map.
No labels/LOC/doc-only overrides. Lack of changed tests alone is not a defect.

`ai_only_eligible` is a conditional, low-risk recommendation based on supplied
assertions, **not an approval**. It requires three distinct non-author actors
and runs with affirmative evidence-bound judgments, no gaps/required findings,
complete six-SDK dispositions, actual candidate unit plus emulator/live and
independent-challenge proof, and verified governance and qualified-scope
assertions. Package/map digests also bind each receipt, including dirty-worktree
content that a git revision alone cannot identify. These requirements intentionally over-approximate ordinary changes
in this first slice; unsupported not-applicable exemptions cannot qualify.
All proofs/roles bind head and actual candidate. A stale base or unknown actual
candidate blocks. Outcome distinguishes blocked missing proof,
needs_contract_decision, changes_required and eligible; correctness itself is
not inferred from map risk or CI greenness. `authorization: none` is invariant.

## Adaptations and source material

Derived from the personal PR Review Router (Stages 0-7), Contract/Deep and Fresh
Eyes review principles, PR Test Model, Skeptic Lens and Engineering Quality
rubric D1/D2/D3/D5 with D6 evidence gates, inspected read-only 2026-12-03 UTC.
This is a small rewrite, not a raw export of personal memory/history.
The existing [.NET scope/provenance](../dotnet/design-handoff.md#84-personal-router-scope-adapted-for-the-shared-design)
retains the larger source protocol. Deliberate adaptations: JSON-only strict
receipts; three required independent roles even on docs; monotone map risk;
six visible SDKs; no posting mode, fallback approval, personal files or hidden
reviewer history. Specialist prompts share the versioned schema. Shell tools
are policy-restricted, not mechanically read-only.

Canonical concepts consulted at `224841039b00500f72c19f1339fcd5f78b3fec0e`:
[session tokens: Merge depends on version and configuration](https://github.com/tvaron3/cosmosdb-design-docs/blob/224841039b00500f72c19f1339fcd5f78b3fec0e/src/content/docs/16-session-tokens.mdx#merge-depends-on-version-and-configuration)
and [retry: 410, identify the policy layer](https://github.com/tvaron3/cosmosdb-design-docs/blob/224841039b00500f72c19f1339fcd5f78b3fec0e/src/content/docs/17-status-codes-and-sdk-retries.mdx#410-identify-the-policy-layer).
These support scoped cross-SDK reasoning, not automatic .NET parity or oracles.

## Before target PR-flow integration

This package is not installed/wired in the .NET repository. Its existing
copilot instructions, issue-fix agent and OpenSpec skills must be reconciled in
a separately authorized PR, not replaced. Needed: trusted read-only runner/tool
allowlist, independent role/implementer identities, required-check and CODEOWNERS
discovery, trusted candidate/artifact/test receipts, actual queue-candidate
reconciliation, protected policy/catalog provenance, retention/re-review state,
adapter freshness/coverage and qualified-scope governance. Python cannot
authenticate supplied assertions; this is not a secure gate against forgery.
The input's `governance` flags are observations, not settings that activate
qualification. No merge executor or credential is present.

Shadow sampling is bounded convenience sampling, not D-11 graduation: report
the selected PRs/revisions, actual role coverage, unresolved proof and platform
limits. Do not calculate unsafe-acceptance rates without independent reference
judgments and a predeclared representative sample/denominator.
