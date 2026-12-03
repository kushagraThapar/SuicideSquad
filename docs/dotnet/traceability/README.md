# .NET SDK behavior-to-test traceability map

**Status: first slice plus five-lane extension (v0.1.0 schema), pinned to Azure/azure-cosmos-dotnet-v3
`417ca338e09e7174c3f4d1a701ff2932d65aa844`** (re-pinned from `5e78c411`; see
`pin.json` `repin_log` for the drift). This is a project-owned assurance
artifact. It is not a contract the SDK has accepted. It does not record CI
results and does not prove correctness. The SDK repository stays read-only: no
SDK code, tests or CI were changed.

The map answers one question mechanically for a future PR reviewer agent:

> Given the files a PR changes, which SDK behaviors are affected? Which tests
> actually assert those behaviors, and how strong is that evidence? Which PR
> CI jobs declare those tests? Which gaps are known? What review-risk tier
> (low/medium/high) should a human see, and why?

```mermaid
flowchart LR
  P[changed path] -->|components.json globs, first match| C[component]
  C -->|lane_ids| L[F-/N- lane]
  P -->|source_refs / test files| B[behavior]
  C -.context.-> B
  B --> T[tests + evidence level]
  T -->|ci_filter over jobs.json| J[declared PR jobs]
  B --> G[gaps]
  C & B & T & G --> R[risk-rules.json -> tier + fired rules]
```

## Layout

| File | What it holds | How it is produced |
|---|---|---|
| [pin.json](pin.json) | SDK and concept-doc pins, drift policy, re-pin steps | hand-edited |
| [components.json](components.json) | L0: 51 ordered components with path globs, base risk, lanes, owners, file counts. Every git-tracked SDK file maps to exactly one component | hand-edited globs; `validate.py --write-owners` fills owners and counts |
| [ci/jobs.json](ci/jobs.json) | PR pipeline model: test jobs, `dotnet test` filters, compile context (TFMs, defines), trigger path excludes, build-only jobs | hand-edited from `azure-pipelines.yml` and `templates/*.yml` at the pin |
| [ci/flaky.json](ci/flaky.json) | Test status: Flaky, Quarantine, Ignore and LongRunning categories, `[Ignore]`, and tests that no PR job selects | `generate.py test-status` |
| [behaviors/*.json](behaviors/) | L1: behaviors per lane, each with tests, evidence levels, assertion lines, declared jobs and gaps | lane mapping plus `run_receipts.py` for E1 |
| [schema/behaviors.schema.json](schema/behaviors.schema.json) | Contract for behavior files | hand-edited; enforced by `validate.py` |
| [gaps/gap-classification.json](gaps/gap-classification.json) | Every recorded gap: existing tests found at the pin, closure class, risk score, rank, proposed test and routing | gap-search agents, normalised to the inventory; checked by `validate.py` |
| [schema/gap-classification.schema.json](schema/gap-classification.schema.json) | Contract for the gap classification | hand-edited; enforced by `validate.py` |
| [risk-rules.json](risk-rules.json) | Tier algorithm, invariants and rules | hand-edited |
| [generated/map.md](generated/map.md) | Readable view of all behaviors | `generate.py map` (do not edit) |

Tools live in [`tools/dotnet-traceability/`](../../../tools/dotnet-traceability/)
and use only the Python 3.12 standard library.

## Evidence ladder

| Level | Meaning | Required fields |
|---|---|---|
| I0 | Inferred from a name or path only | none |
| I1 | The test executes the code but does not assert the behavior | none |
| V1 | Partial: asserts a proxy, only a narrow cell, through mocks that decide the outcome, or the assert lives in a helper (cite the call-site line) | `assertion_lines` |
| V2 | The asserts directly check the stated behavior for the stated cells; a mapper read the test body | `assertion_lines` |
| E1 | V2 plus a passing local run at the pin | `run_receipt` |
| E2, M | Reserved for CI run evidence and mutation or negative-control evidence | not used yet |

Only V and E levels count as verified behavior evidence. L0 path matches are
navigation only (I0). Each `assertion_summary` also says what the asserts do
**not** check.

CI entries use `selection: declared-filter-match`. That means the job's
`dotnet test` filter and compile context select the test. It does **not** mean
the job ran, passed or is a required check: `execution` and `required` stay
`unknown`. `compiled: unknown` marks a test whose preprocessor guards could not
be evaluated. Encryption and Encryption.Custom PR unit tasks build against the
published SDK package (`SdkProjectRef=false`), so they never count as evidence
for core source changes.

## How a reviewer agent consumes the map

1. Run `python3 tools/dotnet-traceability/lookup.py --pr <N> --format json`.
   You can also pass `--diff FILE` or `--files ...`. Add `--sdk <clone>` to
   enable the pin-drift check.
2. Report `tier` with **every** `fired_rules` entry and its detail. The tier is
   a routing signal for humans, never an approval or merge decision.
3. For each entry in `behaviors`, the PR changes either an implementation file
   (`match: implementation`) or a mapped test file (`match: test-file`):
   - read the behavior `statement` and `gaps`;
   - check whether the PR changes the asserted behavior;
   - check whether the listed V2/E1 tests still assert it after the change.
4. `context_behaviors` live in touched components but the PR does not change
   their source files. Use them as review prompts, not as findings.
5. A component with no mapped behaviors fires `R-INSUFFICIENT-EVIDENCE`. The
   reviewer must then establish coverage itself. Never report "covered" from
   L0 alone.
6. The absence of changed test files is **never** by itself a finding (D-02).
   Report missing or insufficient evidence for the touched behavior instead.
7. `test_weakening` lists added `[Ignore]` or Quarantine/Ignore/Flaky categories
   and removed test methods or asserts; lines only moved or re-indented within
   a file are ignored. These need explicit justification
   ([CONTRIBUTING](../../../CONTRIBUTING.md)).
8. If `pin_drift.status` is `drifted`, line numbers and assertions may be
   stale. Say so instead of trusting them.

The tier starts at the highest `base_risk` among touched components. Rules can
only raise it; see [risk-rules.json](risk-rules.json). A rule with `path_globs`
fires for every changed path that matches. `R-BASELINE-CHANGED` uses this to
raise edits to `BaselineTest/TestBaseline/**` to medium. Baseline tests compare
output in a helper (`BaselineTests.cs`), so editing an expected LINQ, query
plan or trace baseline changes the asserted contract without touching an
Assert line, and `R-TEST-WEAKENED` cannot see it.

## Commands

```sh
SDK=<clone of Azure/azure-cosmos-dotnet-v3 at pin.json sdk.commit>
python3 tools/dotnet-traceability/inventory.py --sdk $SDK --out /tmp/inventory.json
python3 tools/dotnet-traceability/validate.py                       # structure only
python3 tools/dotnet-traceability/validate.py --sdk $SDK --inventory /tmp/inventory.json
python3 tools/dotnet-traceability/tests_query.py --inventory /tmp/inventory.json --grep 'SessionContainer' [--json]
python3 tools/dotnet-traceability/generate.py test-status --inventory /tmp/inventory.json
python3 tools/dotnet-traceability/generate.py map
python3 tools/dotnet-traceability/run_receipts.py --sdk $SDK --inventory /tmp/inventory.json   # after dotnet build
python3 tools/dotnet-traceability/lookup.py --files Microsoft.Azure.Cosmos/src/ClientRetryPolicy.cs
```

`validate.py --sdk` fails when any of the following holds:

- the checkout is not at the pin;
- a tracked file is unmapped;
- owners or file counts are stale;
- a mapped test is missing or has moved;
- an assertion line is outside the test span;
- recorded `ci_jobs` differ from those computed from `jobs.json`;
- a behavior file violates the schema;
- a behavior has neither a V-level test nor a recorded gap.

## Inventory and CI-model limitations

- `csharp_scan.py` parses C# with regexes:
  - It approximates attributes, classes and method spans.
  - It does not merge partial classes.
  - It does not attribute inherited test methods to derived classes.
  - It records `DynamicData` but does not expand it.
- Preprocessor guards are evaluated with the defines modelled in `jobs.json`.
  Unknown symbols make a selection `unknown`, never `selected`.
- Only the PR pipeline (`azure-pipelines.yml`) is modelled. The following are
  out of scope:
  - release, nightly, functional and fault-injection integration pipelines;
  - msdata pipelines;
  - branch protection.
- The in-memory emulator jobs (`pr.inmemory.items`, `pr.inmemory.reads`) use
  `selection_mode: manifest-exact`: `run_ci.py` runs exactly the tests listed
  in `InMemoryEmulatorTests/ci-scenarios.json`. `jobs.json` holds a snapshot
  of that manifest, and `validate.py --sdk` fails if it differs from the SDK
  file. A test missing from the manifest is selected by no in-memory job.
- Trigger `path_exclude` matching in `lookup.py` approximates Azure Pipelines
  path-filter semantics.
- At the pin, 118 non-ignored tests are selected by no PR job. Most are
  FaultInjection integration tests, PREVIEW-guarded emulator tests and
  `INTERNAL` unit tests. They appear in `ci/flaky.json` as `NoPrJobSelects`.

## Execution receipts

The user authorised local execution for this slice. `run_receipts.py` runs only
V2 tests in `Microsoft.Azure.Cosmos.Tests`, and only entries that pass become
E1. The receipts record the local environment because it differs from CI: the
net6.0 test assembly is rolled forward to the installed .NET 9 runtime on
macOS, while CI runs net6.0 on Windows. Emulator, live (AAD), thin-client and
companion-package tests were not run locally. They stay at V-level.

## First-slice results

| Lane file | Behaviors | E1 | V2 | V1 | I0/I1 | Gaps (high/medium/low) |
|---|---|---|---|---|---|---|
| [retry-availability](behaviors/retry-availability.json) (F-10–F-12) | 14 | 29 | 2 | 5 | 6 | 1/7/6 |
| [session](behaviors/session.json) (F-09) | 13 | 36 | 1 | 10 | 2 | 5/9/1 |
| [changefeed](behaviors/changefeed.json) (F-22, F-23) | 15 | 20 | 12 | 8 | 0 | 2/8/6 |
| [options](behaviors/options.json) (F-02) | 13 | 18 | 1 | 14 | 1 | 0/6/11 |

Counts are test entries; a test that supports two behaviors counts twice.
They are at the current pin, after the two gap closures below.

- **Execution.** 102 distinct V2 unit tests ran and all passed; per-test trx
  outcomes promoted 104 entries to E1. After the re-pin to `417ca338` every
  stale E1 receipt was re-run and passed (none demoted), and the new
  closing test for G-CF-007E-1 was run and promoted to E1. V2 entries outside
  `Microsoft.Azure.Cosmos.Tests` (emulator and AAD tests) were not run, so
  they remain V2.
- **Cross-check.** An independent agent re-read a seeded random 20% sample
  (24 V2/E1 claims, stratified by lane) against the pinned source. It agreed
  with 22 (91.7%). It downgraded two to V1 and removed their receipts:
  - `CosmosClientOptionsFlows…ToConnectionPolicy` never exercises the
    `DocumentClient` environment-variable path.
  - `TestApplySessionForDataOperation` cannot tell partition-local tokens from
    global ones.

  Verdicts are recorded in each entry's `cross_check`. Unsampled V2/E1 claims
  have had only the mapper's reading.
- **Helper asserts.** V1 needs `assertion_lines` inside the test span. A test
  whose asserts live entirely in a helper may cite the call-site line as V1.
  The retry lane recorded five such tests conservatively as I1 instead.
- **High-severity gaps** (from `gaps`):
  - Direct-mode split and wire-token coverage for sessions.
  - Rejecting a consistency stronger than the account at the handler.
  - Strategy → read-mode mapping.
  - No unit test of `ClearingSessionContainerClientRetryPolicy`.
  - No negative test that single-master writes are never hedged.
  - No PR test of pull-model or processor change-feed splits through the real
    enumerator or lease path.

## Gap classification

[gaps/gap-classification.json](gaps/gap-classification.json) records all 146
gaps at the pin: 64 from the first slice, 79 from the five-lane extension
(query 17, batch/bulk 18, Direct 16, partitioning/caches 12, diagnostics 16)
and 3 later product-decision gaps (G-QUERY-001-3, G-CF-002-3, G-DIAG-002-2). For each gap, lane agents searched the whole SDK
test tree, including the in-memory emulator tests, and recorded existing tests
with the same evidence ladder. Test ids and locations were then normalised to
the inventory, and 47 off-by-one assertion lines were snapped to the adjacent
assert. Each open gap gets the cheapest closure class that can fully close it:

| Class | Meaning | Open gaps |
|---|---|---|
| (a) `inmemory` | Test in `Microsoft.Azure.Cosmos.InMemoryEmulatorTests` using only host capabilities at the pin (Gateway mode, split/merge, multi-region, replication pause/resume, throttling, consistency) | 0 |
| (b) `unit` | Unit test with mocks or fakes in `Microsoft.Azure.Cosmos.Tests` | 8 (5 partially covered) |
| (c) `real-emulator-or-live` | Windows emulator, Direct mode, live or multi-region account; also gaps the in-memory host cannot reach yet | 12 (8 partially covered) |
| (d) `product-decision` | Expected behavior undecided, or a suspected product bug | 20 (9 suspected bugs) |

Two gaps were closed by existing tests, spot-checked against the source:
GAP-REGION-001-a (`LocationCacheTests.VerifyRegionExcludedTest`, single-master
write rows) and G-CF-007E-1
(`ChangeFeedIteratorCore_OnRetriableCosmosException_HasMoreResults`).

104 more gaps are `closed-on-branch` (see below), so
2 + 104 + 0 + 8 + 12 + 20 = 146.

`inmemory` and `unit` gaps that still need work carry `rank_in_class` (risk
score, then severity, then id) across all lanes. The extension re-ranked the
`unit` class globally; `routing.unit.previous_ranks` keeps each first-slice
unit gap's earlier rank, because a parallel SDK session (branch
`kushagrathapar-dotnet-unit-gap-tests`) works from that ranking. The original 10 `inmemory` gaps were routed to
SDK session 8352f34d ("In-memory emulator gap tests"); each `proposed_test`
names the `ci-scenarios.json` group (Items or Reads) it must be added to,
because an unlisted test never runs in PR CI. `lookup.py` shows each gap's
class, rank, risk, routing, branch evidence and emulator limitations, and
`generated/map.md` has the full table.

### Evidence on unmerged SDK branches

That session wrote tests on SDK branch
`kushagrathapar-in-memory-emulator-gap-tests` at
`8642d9ee4f75ae744e31696dbf2637d584a12e29` (not merged). They are recorded
per gap in `branch_evidence`, never in `behaviors/*.json`, because `status`
describes the pin. Run evidence is E1 as reported by that session (10 Debug and
10 Release local runs); this map did not rerun them. Assertions were re-read at
the branch commit:

- Full coverage, status `closed-on-branch`: G-B003-01
  (`ReadConsistencyStrategyWireTests`) and G-OPTIONS-006-02
  (`ConsistencyOverrideTests`; the message check does not assert "Session").
- Partial coverage, risk lowered and `remaining` recorded: GAP-AVAIL-002-a,
  GAP-RETRY-001-a, B-SESSION-008-G1, B-SESSION-008-G2.
- Corroborating only: GAP-REGION-001-a was already closed at the pin.

Later evidence, also re-read at assertion level (a coordinator's relayed
closure claim never overrides that re-read):

- Emulator-test branch head `327a3c7e7e1ec59030ea0a1ffa43151124c68796`
  (host pinned to emulator fork 74ce3c84): full coverage, `closed-on-branch`
  as class `inmemory`, for G-CF-002-1, G-CF-001-2 (`ChangeFeedSplitTests`),
  G-CF-007-1, G-CF-007-2, G-CF-008-1 (`ChangeFeedContinuationTests`) and
  B-SESSION-005-G1 (`SessionIsolationTests`, with negative controls proving
  tokens are sent). These depend on the fork host until its fixes land upstream.
- Emulator-test branch `b23e8944f2b036df83e8612e4be2ffb64ac2f1f5`
  (fork host `a7b9c26637e06b41fd16c22aead7ce646e8c489a`):
  G-CF-011-1 is **closed on branch**, not at the SDK pin.
  `ProcessorHandlesRealSplitWithChildLeases` has V2 assertions for it:
  all 60 IDs, two persisted child leases/no parent, parent 410/1002 and both
  child requests resuming the parent checkpoint. Zero replay is asserted only
  after a confirmed checkpoint, not as an exactly-once contract.
  `ExpiredLeaseIsTakenOverBySecondInstance` has V2 **single-lease** evidence
  for G-CF-008L-1, which stayed **partially covered** in class (c) at that revision:
  long-expiration control retains A; short-expiration B takes ownership within
  10s and receives all 20 new IDs. It does not exercise the recorded
  two-range/all-leases scenario, which remained open until `713ec6f0` below.
  Both methods are listed once in the branch's Items host CI manifest.
- **Inspected head-bound local receipts, not CI:** Items host TRX passed 27/27, including
  both processor methods; Items shared passed 52/52, Reads host 15/15 and
  Reads shared 7/7; the runner self-check passed 7/7. Assigned/verified
  manifests record SDK `b23e8944`, Release/net6.0, and a7b9c266 as the
  environment-supplied host source revision; the session recorded a clean SDK
  worktree before and after the runs. The retained test-source SHA256 matches
  the reviewed branch file. Ten processor loop TRXs (five Debug, five preview
  Release) each passed 2/2. With the split removed, the test timed out waiting
  for all 60 IDs and child leases; with patient expiration reduced to 2s, the
  control failed because B-patient owned the lease instead of A. Both mutation
  diffs and failure TRXs were inspected. The emulator binary SHA256 was recorded,
  but its source-to-binary build provenance was not independently attested.
  Receipt hashes and location are in each gap; the artifacts were copied into
  this mapping session's evidence folder. The earlier parent-revision local
  receipts do not bind the reviewed head, and the separately reported 35/35
  host-suite run still has no inspected receipt. No CI run is claimed.
  The canonical [change-feed reference](https://github.com/tvaron3/cosmosdb-design-docs/blob/224841039b00500f72c19f1339fcd5f78b3fec0e/src/content/docs/12-change-feed.mdx#evidence-limits-and-original-chapter)
  explicitly limits cross-SDK/merge inferences; the .NET assertions, not those
  historical claims, establish these narrowly scoped mappings.
- Emulator-test branch `035f61b103fb0008bad7e4467f4cefe68d7c43ea`,
  [Azure/azure-cosmos-dotnet-v3#6241](https://github.com/Azure/azure-cosmos-dotnet-v3/pull/6241)
  (unmerged, fork host `a7b9c26637e06b41fd16c22aead7ce646e8c489a`):
  G-PART-007-1 was **partially covered at this revision**, in-memory rank 1/risk 6.
  `PartitionTopologyTests.IncrementalRefresh_AfterMerge_ProducesMergedRange`
  asserts one warm range, two split ranges, then one full-keyspace EPK span;
  the refresh reuses the split ETag in `If-None-Match` and drains 200 to 304.
  Both parent IDs are asserted on the buffered response consumed by the SDK,
  **not on the cached `PartitionKeyRange.Parents`** as the original acceptance
  requires. `ContainerCore.GetFeedRangesAsync` at this revision projects cached
  ranges to EPK spans only (lines 263-320); `CollectionRoutingMap.TryCombine`
  retains incoming range objects (lines 221-251), but source reasoning does not
  replace that missing assertion. The gap stayed open without relaxing criteria.
  The host returns the full current range set, not a delta; this does not verify
  service-style delta-only paging. The canonical
  [partitioning reference](https://github.com/tvaron3/cosmosdb-design-docs/blob/224841039b00500f72c19f1339fcd5f78b3fec0e/src/content/docs/04-partitioning.mdx#topology-changes-the-serving-entries)
  distinguishes requested intervals from serving entries; these .NET-specific
  cache conclusions come from the inspected source and assertions.
  Head-bound local receipts passed Items host 28/28/shared 52/52, Reads host
  15/15/shared 7/7, runner self-check 7/7 and ten focused loops (five Debug,
  five preview Release), each 1/1. The fresh-client rebuild negative control
  failed the expected prior-ETag assertion (actual null). Clean-head metadata,
  manifests, restored source matching the branch, mutation diff and TRXs were
  inspected and copied unchanged into this session's evidence folder.
  The binary hash is recorded, not independently source-to-build attested.
  Local evidence is E1: at `2026-12-02T23:33:12Z`, GitHub in-memory
  [Items](https://github.com/Azure/azure-cosmos-dotnet-v3/runs/143872916152)
  and [Reads](https://github.com/Azure/azure-cosmos-dotnet-v3/runs/143872922434)
  checks were in progress; no completed passing CI receipt is recorded.
- Emulator-test branch `6dd8ba65ec2f1824fd67f6dd40ec936d51720110`
  (same unmerged SDK PR and fork host) closes G-PART-007-1 **on branch only**,
  with the original criterion unchanged. The new
  `IncrementalRefresh_AfterMerge_CachedRangeKeepsBothChildParents` makes cached
  membership observable: two isolated clients each hold only one split-child
  token; after refresh, each first merged-range read sends its own token under
  the merged ID. A client holding only the unrelated pre-split range-0 token
  sends none. At this revision, `GatewayStoreModel` resolves the stored range
  with `refreshCache:false` (lines 448-465, 499-521); `AddressResolver` returns
  the cached range (lines 722-762), and `SessionContainer` consults that range's
  `Parents` for the fallback (lines 147-179). Missing either child in the cache
  would fail its client's header assertion. This tests cached membership through
  production behavior, not just wire JSON; no two-token merge in one client
  is claimed. The original method still verifies full bounds and the old ETag.
  The full-set-versus-delta limitation remains; no service delta-only paging
  coverage or coverage at the map's SDK pin is inferred.
  Inspected head-bound local receipts passed Items host 29/29/shared 52/52,
  Reads host 15/15/shared 7/7, runner self-check 7/7 and ten focused loops
  (five Debug, five preview Release), each 2/2. The rebuild control failed
  the old-ETag assertion. The nonparent-token expectation control failed
  because the unrelated root token was correctly omitted; this is not a
  product-code Parents-removal mutation. Source hashes, clean-head metadata,
  manifests, diffs and failure TRXs were inspected and preserved unchanged.
  Binary build provenance remains environment-reported, not independently
  attested. Evidence is E1: at `2026-12-02T23:45:18Z`, GitHub in-memory
  [Items](https://github.com/Azure/azure-cosmos-dotnet-v3/runs/143875970974)
  and [Reads](https://github.com/Azure/azure-cosmos-dotnet-v3/runs/143875977825)
  checks were in progress; no completed passing CI receipt is recorded.
- Emulator-test branch `713ec6f065182aa8aaf7ae9fb76ee2b86054a825`
  (same unmerged SDK PR, fork `a7b9c266`) closes four more gaps **on branch
  only**: G-CF-008L-1, G-BATCH-012-1, G-DIAG-001-2 and G-DIAG-005-1.
  The new lease test checks both split-child lease IDs, all owners A before
  expiration and B after takeover in under 15s, union delivery of all 20 new
  IDs and at least one delivery by B. It does not claim B-exclusive or
  exactly-once delivery. This completes the previously missing multi-range
  scenario, not a relaxation to the earlier single-lease test.
  Two test-plan corrections are grounded in production source at that revision:
  `EqualPartitionsBalancingStrategy.cs:37-90,110-169` can steal an unexpired
  lease when below target. A therefore uses a ten-minute acquire interval to
  avoid stealing back; the B-expiration-60s negative control must fail
  **all-B ownership**, not demand zero theft. The original owner/delivery
  assertions remain. `TraceWriter.TraceJsonWriter.cs:229-239,290-293` emits
  `HttpResponseStats` under `Client Side Request Stats`, with enum string
  `Created` for 201, not a `GatewayStatistics` JSON field. The create test
  checks one Document-create entry, endpoint authority and response/wire
  activity-ID correlation, not an entire golden JSON shape. The patch test
  proves stale-ETag 412/no mutation followed by current-ETag 200/new ETag.
  The throttling test proves actual 429/3200, positive retry delay,
  nonnegative charge and correlated activity ID/diagnostics.
  Inspected head-bound local receipts passed Items host 33/33/shared 52/52,
  Reads host 15/15/shared 7/7, runner self-check 7/7 and ten focused loops
  (five Debug, five preview Release), each 4/4. Four retained controls fail
  as intended: unexpired B cannot own every lease; a current-ETag patch does
  not throw; expected `OK` differs from serialized `Created`; the first POST's
  activity ID differs from the rejected POST's. These are the controls
  actually run, not all alternatives in the proposed tests. Clean-head
  metadata, revision-bound manifests, scripts, diffs and TRXs were inspected
  and copied unchanged. Binding relies on recorded HEAD/manifests/restore
  guards, not an independently hashed retained source snapshot or attested
  emulator build. Evidence remains E1; no CI test receipt inspected.
  G-DIAG-002-1 then moved to (c) for the loopback-host fidelity blocker
  below, and is now closed-on-branch at `4d00631e` (next bullet). No currently ranked in-memory gaps remain; this is not full SDK
  coverage or proof that all remaining gaps are impossible on a future host.
- Emulator branch at `ed3f1ba6633a4a8d8f6070b65f9a3151e3caa7c3` (fork
  `1c4f7fa5`; first verified at `4d00631e` with fork `cb19f96d`; the test file
  is unchanged between them), part of unmerged SDK PR Azure/azure-cosmos-dotnet-v3#6241):
  G-DIAG-002-1 is closed-on-branch. `ReplicationRoutingTests.SessionReadRetryRecordsBothContactedRegions`
  reads through the global endpoint with West paused. It asserts exactly two
  item reads (West 404/1002, then East 200) and that `GetContactedRegions()`
  equals {West US=West authority, East US=East authority} as a multiset. The
  fixture asserts that the regional hosts and the global host are distinct.
  Inspected receipts (E1, no CI): clean head bound to sdkRevision and fork;
  Reads host 16/16, shared 7/7; Items 34/34 and 52/52; full Debug suite
  50/50; five Debug and five Release loops. Both receipt sets were inspected. Two test-side negative
  controls fail as intended: a regional default endpoint and swapped
  region/authority pairs. Limits: two regions tested (1c4f7fa5 gives more
  regions distinct hosts where bindable, untested), Gateway 1.x, global default
  endpoint only, fork-only host. The regional-default-endpoint control
  reproduces a separate mislabel (the East retry reported as West US;
  `LocationCache.cs:213-233` with `GatewayStoreModel.cs:86-90`), recorded as
  suspected bug G-DIAG-002-2 and not covered by this test.
- Unit branch `kushagrathapar-dotnet-unit-gap-tests` at
  `4540869a9a1b2c4806ab8064ab0baf79a3bc6e2a`: full coverage for 16 gaps
  (G-DIRECT-001-1, G-DIRECT-005-1, G-DIRECT-011-1, G-QUERY-003-1,
  G-QUERY-004-1, G-PART-013-1, G-BATCH-009-1, G-DIAG-009-1, B-SESSION-004-G1,
  B-SESSION-006-G1, B-SESSION-008-G2, B-SESSION-009-G1, B-SESSION-010-G1,
  G-OPTIONS-006-01, GAP-AVAIL-002-a, GAP-RETRY-001-a). Where earlier emulator
  evidence existed, it is kept in notes. Partial: B-SESSION-008-G1 (request-level
  Strong rejection is only on the emulator branch), GAP-RETRY-004-a (asserts
  `>= 1` account refresh, not exactly one). G-PART-013-2 was partial at that
  revision; see the later fix below. Not covered: B-SESSION-010-G2; B-SESSION-004-G2 stays a
  product decision (the branch locks in the current merged token only).
- Unit branch `4b2aeeadcbdabe9ff05e315eecbb8efb79923514` closes G-PART-013-2
  **on branch only**. All three remaining copy-paste sites independently
  assert `messageResult`, and both chained overloads are verified once.
  These default-response delegation tests alone do not prove 410/1000 parity:
  the mapping also includes inherited handler tests for actual 410/1000
  responses (retry once, then stop) and the exception-path policy comparator,
  all re-read at 4b2aeead. Focused runs and negative controls are **reported
  only**, using .NET 9 roll-forward for net6.0; no retained receipt inspected
  and no CI execution claimed. This brings unit branch closures to 17.
- Three further unit branches, all unmerged, based on upstream main
  `04e7bfa` (a descendant of the pin), tests only. Each gap was re-read at
  assertion level; author closure claims were not accepted on their own.
  Local receipts were inspected. Unless noted below, none binds a recorded
  SDK revision. No CI run exists, so execution is E1-limited (details in
  each gap's `run_evidence`).
  - `kushagrathapar-unit-options-diagnostics`, first verified at
    `ce136756` and re-verified at
    `c977b3279535c823bcf478cb0e0939422832d6e7`: 17 closed on branch
    (G-OPTIONS-001-01, -001-02, -002-01, -003-01, -004-01, -005-01, -006-03,
    -008-01, -009-02, -009-03; G-DIAG-003-1, -004-2, -006-1, -007-1, -008-1,
    -010-1, -013-1). Unlike the other unit branches, this one has head-bound
    receipts: every log records `head=c977b327`; GA Debug passed 225/225 and
    preview Release 229/229, with separate per-mutant TRXs. At `ce136756`,
    G-DIAG-003-1 was partial (test-owned root trace, handler only). It now
    closes with a public `ReadItemAsync` against a mocked store (429, then
    200) asserting the SDK-owned root trace and both transport attempts,
    killed by four mutants. The Direct path that converts a thrown 429 is not
    exercised. G-DIAG-007-1 now has disabled-row negative controls at the
    factory and the `ShouldRecordTelemetry` gate. G-OPTIONS-009-03's 9 rows,
    the 100-to-50 mutant and the lower-bound mutant are now receipt-backed.
    G-OPTIONS-009-01 and G-DIAG-001-1 have no new test. G-DIAG-012-1 moves to
    (d): max 5.01 vs 5 is HDR bucket precision, an acceptance decision.
  - `kushagrathapar-unit-direct-retry-availability` at
    `5d5f78d652128357b124a32aca8783ce89785f82`: 18 closed on branch
    (GAP-AVAIL-001-a, -003-a; GAP-REGION-002-a; GAP-RETRY-001-b, -002-a,
    -002-b, -003-a, -004-a, -005-a, -006-a; G-DIRECT-001-2, -002-1, -003-1,
    -003-2, -004-1, -005-2, -008-1, -011-2). G-DIRECT-007-1 is partial
    (refresh is lookup-driven; absence before the threshold is not asserted).
    G-DIRECT-010-1 moves to (d): exceptionless flags are not copied to barrier
    requests, and the existing test is Ignored as intentionally outside the v3
    migration.
  - `kushagrathapar-unit-batch-part-session` at
    `cf1402bdcb123eaf338332b9a22034efaa261640`: 18 closed on branch
    (B-SESSION-001-G1, -003-G1, -007-G1, -008-G1; G-BATCH-001-1, -004-1,
    -005-1, -006-1, -008-1, -008-2, -011-1; G-PART-002-1, -003-1, -004-1,
    -005-1, -006-1, -008-1, -009-1). Partial, pending owner acceptance of a
    criterion correction: G-BATCH-002-1 (no `InvalidServerResponse`
    substatus exists; the message is asserted) and G-PART-014-1 (no stream
    create without a partition key exists; typed create is tested). Suspected
    product bugs moved to (d): B-SESSION-010-G2 (first retry delayed to the
    minimum window when max retries is 2), B-SESSION-011-G1 (404/1002 session
    token captured on the status-code path) and G-BATCH-002-2 (schema-header
    corruption escapes as `ContractViolationException`; qualified as an
    unhandled decoder-exception path pending decision, since the SDK has no
    catch and converts only non-success HybridRow results to 500). Evidence is
    revision-bound: each receipt records head = origin = `cf1402bd` with a
    clean tree; GA Debug and preview Release cohorts pass (focused 53/53,
    related 331/331, post-mutation 53/53); 27 single-mutant runs (GA Debug,
    focused filter) each kill their target test and restore cleanly; the
    three suspected-bug probes reproduce in both configurations. macOS only,
    no CI.
  - `kushagrathapar-unit-gaps-query-change-feed` at
    `8c37596b0e286381dc00bf6d4c64cfe8f247b1f2` (first verified at
    `51acd6fd`): 19 closed on branch
    (B-013-G1, B-014-G1; G-B004-01; G-CF-003-1, -004-1, -005-1, -009-1,
    -010-1, -023-1; GAP-005-a; G-QUERY-001-1, -002-1, -003-2, -004-2, -007-1,
    -008-1, -010-1, -012-1, -014-1). Partial: G-QUERY-005-1 (no end-to-end
    resume after split; source shows overlap mapping or 400, so the criterion
    should be made exact) and G-QUERY-009-1 (the negative page size is
    deliberately sent as 2147483647, not -1, a proposed criterion correction;
    `MaxBufferedItemCount` is stored but no pipeline consumer was found,
    OBS-QUERY-MAXBUFFERED-NOT-CONSUMED). G-QUERY-001-2 has no test: native
    interop needs a Linux x64/arm64 or Windows x64 runner. G-B001-01 moves to
    (d) as a suspected bug: an STJ serializer selection can never be cleared.
    At `8c37596b`, G-QUERY-004-2 now asserts the RID resume filter on the
    wire (the RID-null mutant is killed). G-QUERY-005-1 gains split-resume
    exactly-once and unresolvable-token 400 tests (each kills its mutant) but
    stays partial pending owner acceptance of the contract. G-QUERY-009-1 is
    unchanged: branch coverage partial, and no `MaxBufferedItemCount` consumer.
    Head-bound receipts: GA Debug 52/52, preview Release 52/52 with
    `IsPreview=true`, and the disabled session-merge configuration 1/1 in a
    separate process. The mutation logs record no HEAD, so they bind by
    timestamp and test name.
  - Criterion corrections grounded in source are recorded in notes, e.g. the
    `json_patch` typo is fixed to `application/json-patch+json`, idle closure
    fires at 30 s, and the Gone backoff starts with an immediate retry.
- Caveat: the query drain tests use an unseeded `new Random()`.
- `observations` in the JSON records behaviors the tests lock in that are not
  bugs: request `QueryTextMode` overrides the client setting (non-nullable);
  `StoreReader` with `requiresValidLsn=false` counts Gone toward quorum; bulk
  congestion drops by min(5, degree/2); Session, Eventual and ConsistentPrefix
  accept each other's levels. `branch_test_fixes` records test-defect fixes on
  the unit branch.

When a branch merges, re-pin, move its tests into `behaviors/*.json`, and
recheck each gap's status.

### In-memory emulator limitations

`emulator_limitations` records host gaps at the original pin `13b9707` and
later fork-fidelity findings, referenced by id; `validate.py` rejects an
`inmemory` gap that references one.

- EMU-RID-METADATA-404: RID-addressed collection and pkranges reads return
  404 at the original host pin, so change feed fails with "Stale cache for rid"
  and session tokens are never sent. This initially blocked nine gaps:
  G-CF-001-2, G-CF-002-1,
  G-CF-002-2, G-CF-007-1, G-CF-007-2, G-CF-008-1, G-CF-008L-1, G-CF-011-1,
  B-SESSION-005-G1. Eight are now closed on an SDK branch with passing evidence
  against the fork; the original host pin remains affected. G-CF-002-2
  remains open.
- EMU-NO-FAILOVER: no region-offline or failover routes (GAP-REGION-002-a,
  GAP-RETRY-002-a, GAP-RETRY-004-a stay unit).
- EMU-GATEWAY-ONLY: no Direct endpoint (GAP-016-a, GAP-RETRY-002-b,
  GAP-RETRY-005-a, B-SESSION-003-G1, B-SESSION-004-G1, B-SESSION-007-G1).
- EMU-SM-SESSION-REGION-ID (fidelity): single-write session tokens carry the
  serving region's id, so merging East and West tokens throws in
  `VectorSessionToken.Merge`.
- EMU-REGIONAL-DIAGNOSTICS-LOOPBACK-HOST (fidelity, fork `a7b9c266`):
  default/regional endpoints share `127.0.0.1` with different ports.
  At SDK `713ec6f0`, `LocationCache.TryGetLocationForGatewayDiagnostics`
  (`LocationCache.cs:213-232`) compares only `UriComponents.Host` with the
  default endpoint and returns no region for a matching single-write endpoint.
  Read receipts contain three different-port loopback endpoints; the test
  author reports an empty region set despite regional wire retries.
  G-DIAG-002-1 therefore moves to (c), unchanged acceptance criteria.
  Its test is held outside the SDK commit; no passing receipt is recorded.
  A distinct-regional-hostname fix is in progress, not verified or assumed
  fixed. This is not a suspected SDK product bug.
  Later fixed on fork `cb19f96d` (distinct `127.0.0.1`/`localhost` regional
  hosts and an `[::ffff:7f00:1]` global endpoint), extended by `1c4f7fa5`
  (per-region probing of `127.0.0.1`, `localhost`, `[::1]`, `127.0.0.2`+);
  see the `ed3f1ba6` bullet.

Host fixes on the emulator fork (kushagraThapar/azure-sdk-for-rust, branch
`kushagrathapar-emulator-rid-metadata`, unmerged, read via `gh` and not run)
are recorded as `fixed_on_branch` on the limitation. They close no gap on their
own; gaps close only on passing .NET test evidence.

- 8be02171: EMU-RID-METADATA-404 and EMU-SM-SESSION-REGION-ID.
- 74ce3c84: EMU-CF-304-NO-ITEM-COUNT (change feed and pkranges 304s lacked
  `x-ms-item-count`; tagged on the 8 change feed gaps).
- a7b9c266: EMU-EMPTY-QUERY-ENGINE-CONFIG (the account read returned
  `queryEngineConfiguration: "{}"`, so every SQL query failed in the .NET SDK).
  G-CF-011-1 and G-CF-008L-1 are closed on the SDK branch using this fork;
  G-DIAG-011-1 and G-QUERY-011-1 still await test evidence.
- cb19f96d, extended by 1c4f7fa5: EMU-REGIONAL-DIAGNOSTICS-LOOPBACK-HOST;
  G-DIAG-002-1 is closed on the SDK branch at `ed3f1ba6` using 1c4f7fa5.
  G-QUERY-011-1 is also blocked by EMU-QUERY-OFFSET-CONTINUATION.
- Still open: EMU-SPLIT-1007-SURFACED (fidelity, host 74ce3c84). During a
  manual split the host returns 410/1007 to Gateway-mode clients, while the
  real Gateway retries 1007 internally with a range refresh
  (cosmosdb-design-docs `02-gateway-layer.mdx#410-gone-handling-in-the-gateway`).
  It blocks G-CF-002-2.

With RID metadata fixed, G-PART-007-1 moved to (a); the batch and partitioning
gaps lost their RID-404 tag but stay in their class for their other reasons.
G-DIAG-011-1 moved from (a) to (c) under EMU-EMPTY-QUERY-ENGINE-CONFIG.

The extension inspected the host source at 13b9707 for query and batch/bulk
and added nine limitations:

- EMU-RID-METADATA-404 also blocks most query and bulk testing: per the query
  and batch lane agents, SQL queries and bulk resolve partition key ranges by
  collection RID. So query and batch/bulk gaps are mostly (b) or (c). The
  existing in-memory tests only run PK-scoped `GetItemQueryIterator` calls
  without query text (`ItemTests.cs:167`, `PartitionTopologyTests.cs:159`),
  so SQL-text query support on the host is unverified either way.
- Query: EMU-QUERY-NO-AGGREGATE-REWRITE, EMU-QUERY-GROUPBY-METADATA,
  EMU-QUERY-NO-VECTOR-HYBRID and EMU-QUERY-OFFSET-CONTINUATION.
- Batch/bulk: EMU-BATCH-JSON-ONLY (no HybridRow batch bodies),
  EMU-BATCH-NO-PATCH-OP, EMU-NO-BULK-NONATOMIC and the fidelity issue
  EMU-PATCH-FILTER-PREDICATE-IGNORED.
- Partitioning: EMU-PK-MISMATCH-NO-SUBSTATUS (fidelity).

The five new (a) gaps, in rank order, are G-BATCH-012-1 (point patch with a
stale If-Match returns 412; the host checks If-Match on patch), G-DIAG-002-1,
G-DIAG-005-1, G-DIAG-011-1 and G-DIAG-001-2. G-DIAG-011-1 later moved to (c) (see
above); the current (a) order is G-PART-007-1, G-BATCH-012-1, G-DIAG-002-1,
G-DIAG-005-1, G-DIAG-001-2.

Other findings from the search:

- B-SESSION-010's statement was corrected:
  `ClearingSessionContainerClientRetryPolicy` clears tokens once and returns
  the inner no-retry result; it does not retry.
- The duplicate gap id `G-CF-008-1` was split; the lease-takeover gap on
  B-CHANGEFEED-008 is now `G-CF-008L-1`. `validate.py` now rejects duplicate
  gap ids.
- The suspected product bug is G-CF-001-1: `HasMoreResults` stays true after
  a 400 for a bad continuation token.
- Product decisions: B-SESSION-004-G2 (.NET merges parent tokens on a
  partition merge, which concept doc 16 says not to do), G-OPTIONS-007-01
  (options clone is shallow), G-CF-006-1, GAP-016-a.
- Extension product decisions: G-QUERY-002-2 (ODE continuation after a split),
  G-BATCH-003-1 (no client-side 100-operation or size limit:
  `SinglePartitionKeyServerBatchRequest` passes `int.MaxValue`),
  G-BATCH-011-2 (patch retried after a lost response may double-apply),
  G-DIRECT-008-2, G-DIAG-006-2 (RequestCharge after retries: final attempt or
  sum). G-DIAG-004-1 is a suspected bug: in Gateway mode
  `GetFailedRequestCount` is always 0.
- G-QUERY-001-3 is a suspected bug (risk 7): the `QueryPartitionProvider`
  constructor (`QueryPartitionProvider.cs:50-68`) can throw before
  `serviceProviderStateLock` is assigned; the finalizer's `Dispose(false)` then
  runs `lock(null)` (line 439) and crashes the process. It was observed on the
  in-memory emulator test host. Candidate fix: assign the lock first or
  null-guard `Dispose`.
- G-CF-002-3 is a product decision (risk 5): the pull-model change feed
  iterator treats 410/1007 as terminal. `FeedIteratorInternal.IsRetriableException`
  covers 429/408/503 only, `IsSplitException` covers 1002 only, and
  `ChangeFeedIteratorCore` sets `hasMoreResults=false`; legacy
  `StandByFeedIteratorCore`, `FeedRangeCompositeContinuation` and the processor's
  `ExceptionClassifier` handle 1007. The real Gateway and the Direct retry
  policies normally absorb 1007, so this matters only after their budgets run
  out or on a host that surfaces it.

### Test defects found in the extension

These tests run but do not assert what their names say. Evidence is capped
accordingly, and the defect is recorded on the behavior:

- `SanityQueryTests.cs:540` discards the result of `Enumerable.Append`, so the
  ServiceInterop half of the query-plan test never runs.
- `QuorumReaderTests.cs:152` asserts that Gone replicas *are* included,
  contradicting its name.
- `PartitionKeyInternalTest.cs:564` uses `StringAssert.Equals` (object
  equality, a no-op), so the V1 hash vectors are unchecked.
- `BatchAsyncBatcherTests.cs:778` checks operation 2 twice and never
  operation 3; `RetriesOn413_3204` actually tests substatus 3402.
- Tests named `DoesNotRetryOn410` assert a retry; `PartitionKeyRangeHandlerTests`
  has a copy-paste error.
- `DispatcherIdleTimerFixTests` only check method signatures by reflection.
- Ignored or outside PR CI: `TestQueryNonExistentRangeInContinuationToken`,
  `FullPipelineTests.GroupBy`, `BatchRateLimitingAsync`, two
  `ConsistencyWriterTests`; `FaultInjectionDirectModeTests` run in no PR job;
  the QueryAsync and TypedPoint trace baselines run only in
  `pr.emulator.flaky`.
- Baseline equality is asserted in a helper (`BaselineTests.cs:136`), so
  baseline tests rate at most I1 in this map.

### Lookup dry runs (nothing posted)

These are recent merged SDK PRs, run with `lookup.py --pr N --repo Azure/azure-cosmos-dotnet-v3`:

| PR | Tier | Why |
|---|---|---|
| Azure/azure-cosmos-dotnet-v3#6214 (thin-client compound session tokens) | high | It touches the implementation files of B-SESSION-001/005/006/007/011; `R-HIGH-RISK-GAP` fires on B-SESSION-006 (no Direct wire-token test) |
| Azure/azure-cosmos-dotnet-v3#6210 (pkrange cache 429) | high | The base risk of `core.metadata-caches`. The first version of `lookup.py` flagged moved asserts as weakening; moved or re-indented lines are now ignored |
| Azure/azure-cosmos-dotnet-v3#6225 (hierarchical PK query plans) | high | `R-VERIFICATION-SURFACE` (pipeline YAML), `R-CROSS-LANE` (F-08, F-16, F-17), and two removed asserts in `CosmosTargetsInteropPublishTests` that need justification. Rerun after the extension: it now touches B-QUERY-002 and B-QUERY-010, so `R-INSUFFICIENT-EVIDENCE` (query was L0) no longer fires |
| Azure/azure-cosmos-dotnet-v3#6228 (removes full-text test skips) | low | Test-only, no weakening |

## First slice and later lanes

The first slice maps the user-selected lanes:

- retry and availability (F-10, F-11, F-12)
- session and consistency (F-09)
- change feed (F-22, F-23)
- options (F-02)

The extension maps five more lanes (66 behaviors, 121 in total):

- query (F-16, F-17): `behaviors/query.json`
- batch and bulk (F-19, F-20): `behaviors/batch-bulk.json`
- Direct transport (F-13): `behaviors/direct.json`
- partitioning and caches (F-07, F-08): `behaviors/partitioning-caches.json`
- diagnostics (F-28): `behaviors/diagnostics.json`

Every other component is L0 only, so a PR touching it gets
`R-INSUFFICIENT-EVIDENCE`. See [generated/map.md](generated/map.md) for the
current behaviors, evidence and gaps. Suggested next lanes: the companions
(N-04, N-05, N-06).

Peer-SDK parity (`peer_sdk_refs`) is not researched yet.

## Maintenance

- **Re-pin.** Follow `pin.json` `repin_procedure`: rebuild the inventory, run
  `validate.py --sdk`, then fix moved tests and assertion lines. Lane owners
  re-read any test whose body changed and re-run receipts.
- **Add a lane.**
  - Write `behaviors/<lane>.json` against the schema, starting each test from
    `tests_query.py --json`.
  - Make `validate.py` pass.
  - Have about 20% of V2 claims independently cross-checked (recorded in
    `cross_check`).
  - Regenerate `generated/map.md`.
- Cosmos concepts are cited from
  [cosmosdb-design-docs](https://github.com/tvaron3/cosmosdb-design-docs) at
  the commit in `pin.json`.
