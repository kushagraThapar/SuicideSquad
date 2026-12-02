# .NET product-decision gap triage

**Status:** decision input for owners — not a decision record. No SDK code was changed.
Recommendations are proposals; each needs the named owner's sign-off.

## Scope and provenance

- **Gaps:** the 13 `closure_class: product-decision` gaps in the .NET behavior-to-test map,
  plus G-OPTIONS-009-03 (a `unit` gap added at the coordinator's request after a targeted run
  contradicted its acceptance criterion),
  `docs/dotnet/traceability/gaps/gap-classification.json` on branch
  [`kushagrathapar-dotnet-behavior-test-map`](https://github.com/kushagraThapar/SuicideSquad/tree/kushagrathapar-dotnet-behavior-test-map/docs/dotnet/traceability)
  at `bf871924`. That file is owned by another session and is **not** edited here;
  suggested record corrections are listed in [Record discrepancies](#record-discrepancies).
- **.NET source:** [`Azure/azure-cosmos-dotnet-v3`](https://github.com/Azure/azure-cosmos-dotnet-v3/tree/04e7bfaebf285312dd1931880f73c488dfa72a67)
  `main` at `04e7bfae` (2026-12-02). The map's pin is `417ca338`; every cited file was
  checked for drift between the two and none affects these findings. Short paths such as
  `ChangeFeedIteratorCore.cs:256` are relative to `Microsoft.Azure.Cosmos/` (`src/`,
  `Direct/src/`, `tests/`) and resolve uniquely by file name at that commit.
- **Concept docs:** [`tvaron3/cosmosdb-design-docs`](https://github.com/tvaron3/cosmosdb-design-docs)
  at `22484103`, `src/content/docs/NN-*.mdx`. Several cited passages sit in sections the
  docs themselves label *historical reference, not revalidated*; that is called out where it matters.
- **Peer SDKs (current `main`, 2026-12-02):** Java `azure-sdk-for-java@ed606676`
  (`sdk/cosmos/azure-cosmos/src/main/java/com/azure/cosmos/`), Python
  `azure-sdk-for-python@cd741724` (`sdk/cosmos/azure-cosmos/azure/cosmos/`), Go
  `azure-sdk-for-go@fe7b7eba` (`sdk/data/azcosmos/`), Rust `azure-sdk-for-rust@ae748ad6`
  (`sdk/cosmos/`). Peer paths in the matrices are relative to those roots.
- **Method and limits:** static source reading only. Nothing was built, run or reproduced.
  "Inferred" marks conclusions drawn from code structure rather than read directly.
  "N/A — feature absent" is backed by the search stated in the cell.

## Decision summary

| # | Gap | Area | Risk | Record bug flag | Triage verdict | Recommendation | Confirmation needed from |
|---|---|---|---|---|---|---|---|
| 1 | [G-QUERY-001-3](#g-query-001-3--querypartitionprovider-finalizer-crashes-after-failed-construction) | Query | 7 | true | **Bug (high)** — finalizer `lock(null)` crashes the process | Assign lock first + null-guard `Dispose(bool)`; add finalizer test | Query owner (fallback for empty config) |
| 2 | [G-CF-001-1](#g-cf-001-1--pull-model-change-feed-hasmoreresults-stays-true-after-a-400-malformedcontinuationtoken) | Change feed | 4 | true | **Bug (med-high)** — `while (HasMoreResults)` spins on 400 forever | Set `hasMoreResults = false` on the init-failure 400 | Change feed owner |
| 3 | [G-CF-002-3](#g-cf-002-3--4101007-completingsplit-is-terminal-in-changefeediteratorcore-but-treated-as-a-split-elsewhere) | Change feed | 5 | false | **Likely bug (medium)** — 1007 ends iteration; every peer and other .NET paths treat it as a split | Treat 410/1007 as a split with bounded refresh | Gateway team (does prod surface 1007?) |
| 4 | [G-BATCH-011-2](#g-batch-011-2--non-idempotent-patch-incrementadd-may-double-apply-on-retry-after-a-lost-response) | Batch/patch | 4 | false | **Undetermined, leaning bug (medium)** — sent-but-unacked patch can be replayed; all 4 peers guard patch | Exclude Patch from ambiguous retries now; opt-in non-idempotent retry option later | SDK owners (meaning of service 503) |
| 5 | [G-DIAG-004-1](#g-diag-004-1--getfailedrequestcount-counts-only-direct-store-failures-and-ignores-gateway-http-failures) | Diagnostics | 4 | true | **Bug (medium)** — Gateway failures always count 0 | Count Gateway failures with the same 404/0, 409/0, 412/0 exclusions; update XML doc + changelog | Diagnostics owner (behavior change) |
| 6 | [G-DIAG-006-2](#g-diag-006-2--after-sdk-retries-responserequestcharge-is-sometimes-cumulative-and-sometimes-only-the-final-attempt) | Diagnostics | 5 | false | **Partial bug** — RU after retries is cumulative for Direct reads, final-attempt for writes/Gateway | Document + pin now; design review for a total-RU diagnostics API | Diagnostics owner; Java team (doc mismatch) |
| 7 | [G-QUERY-002-2](#g-query-002-2--ode-continuation-resumed-after-split-throws-invalidoperationexception) | Query | 3 | false | **Not a bug; contract inconsistency** — raw `InvalidOperationException` | Resume transparently via existing fallback; else `CosmosException` 400 | Query pipeline owner |
| 8 | [G-OPTIONS-007-01](#g-options-007-01--shallow-cosmosclientoptionsclone-shares-applicationpreferredregions--customhandlers-with-the-caller) | Options | 4 | false | **Bug-adjacent (doc accuracy)** — routing is snapshotted; only the `ClientOptions` view aliases | Deep-copy the two collections in `Clone()` | .NET API owners |
| 8a | [G-OPTIONS-009-03](#g-options-009-03--azure_cosmos_max_operations_in_batch_request-range-acceptance-criterion-says-150-sdk-enforces-1100) | Options | 2 | false | **Not a bug — stale criterion (high)**: SDK cap 100 matches the service limit; "50" came from a test sample value | Correct the criterion to 1..100; add the range test; document "lower only" | Map owner (record fix) |
| 9 | [B-SESSION-004-G2](#b-session-004-g2--session-token-for-merge-target-ranges-all-max-merge-of-parent-tokens) | Session | 5 | false | **Not a bug vs peers** — .NET, Java, Python, Rust all send all-max merged token; only historical doc disagrees | Confirm with service, default to keeping behavior and fixing doc 16 | Backend/session team |
| 10 | [G-CF-006-1](#g-cf-006-1--allversionsanddeletes-with-beginning-or-starttime-client-side-validation-vs-passthrough-of-the-service-400) | Change feed | 3 | false | **Not a bug** — peers split 2–2 | Keep pass-through; document the 400; add test | Change feed owner |
| 11 | [G-BATCH-003-1](#g-batch-003-1--transactional-batch-100-op--2-mb-limits-are-enforced-only-by-the-service) | Batch | 2 | false | **Not a bug (high)** — all 5 SDKs defer to service | Keep; document; add sent-once test | — |
| 12 | [GAP-016-a](#gap-016-a--hub-region-caching-compiled-out-of-the-internal-flavor) | Availability | 2 | false | **Not a bug (deliberate, PR #5648)** | Source comment now; `INTERNAL` test leg later | PPAF owners, internal-flavor consumers |
| 13 | [G-DIRECT-008-2](#g-direct-008-2--validatesreadmultiplereplicaasyncexcludesgonereplicas-asserts-the-opposite-of-its-name) | Direct | 2 | false | **Test-quality only (high)** | Rename test, fix message, add `requiresValidLsn: true` case | Compute team (test owner) |

Rows are ordered by suggested priority: data-correctness and crash risks first, then contract
inconsistencies, then documentation-only decisions.

## Known related concerns

- **QueryPartitionProvider finalizer crash** is gap G-QUERY-001-3. Triage confirms it by
  source reading: the constructor throws on an empty `queryEngineConfiguration`
  (`QueryPartitionProvider.cs:59`) before assigning the lock (`:67`), and the finalizer's
  `Dispose(false)` locks on it (`:439`). A side finding — `DocumentClient.cs:1606` disposes
  the `AsyncLazy`'s `Task`, not the provider — is recorded there as a separate follow-up.
- **Gateway failed-request diagnostics always zero** is gap G-DIAG-004-1. Only the Direct
  `RecordResponse` path increments the counter
  (`ClientSideRequestStatisticsTraceDatum.cs:295-303`); `RecordHttpResponse` and
  `RecordHttpException` never do. The Gateway fault-injection assertion of 0 runs only on
  successful responses, so it is not evidence that the exclusion was intended.

## Cross-SDK overview

Behavior of the other SDKs on the same question. ✅ = same as .NET today,
❌ = differs, — = feature absent. Details and citations are in each gap's matrix.

| Gap | Java | Python | Go | Rust |
|---|---|---|---|---|
| B-SESSION-004-G2 merge-target token | ✅ | ✅ | — | ✅ |
| G-CF-001-1 iteration ends on malformed token | ❌ (throws) | ❌ (raises) | ❌ (drops token) | ❌ (planning error) |
| G-CF-006-1 AVAD+Beginning pass-through | ❌ (client validates) | ❌ (client validates) | — | ✅ |
| G-CF-002-3 1007 terminal in pull model | ❌ (split) | ❌ (split) | ❌ (split) | ❌ (split) |
| G-OPTIONS-007-01 options aliasing | ❌ (aliases more; routing reads live list) | ❌ (routing reads live list) | ❌ (shared slice) | ❌ (owned by value) |
| G-OPTIONS-009-03 bulk batch-size cap = 100 | ✅ (100; clamps silently instead of throwing) | — (no bulk) | — (no bulk) | — (no bulk; emulator models service 100) |
| GAP-016-a hub-region caching | ≈ (header + PPAF override, no success cache) | — | — | ✅ (implemented) |
| G-DIRECT-008-2 Gone included iff `!requiresValidLsn` | ✅ | — | — | — |
| G-QUERY-001-3 native provider lifetime | — | — | — | ❌ (`Result`-returning ctor; safe) |
| G-QUERY-002-2 ODE resume after split | — | — | — | — |
| G-BATCH-003-1 no client-side limit | ✅ | ✅ | ✅ | ✅ |
| G-BATCH-011-2 patch replayed after ambiguous failure | ❌ (opt-in, patch off) | ❌ (opt-in, patch off) | ❌ (only if not sent) | ❌ (fail closed) |
| G-DIAG-004-1 Gateway failures counted | — (no API) | — | ❌ (counted) | — (no API) |
| G-DIAG-006-2 RU after retries | ❌ (final attempt) | ❌ (final) | ❌ (final) | ❌ (final; exact total in diagnostics) |

## Record discrepancies

Corrections for the owner of `gap-classification.json` (not applied here):

- **G-CF-002-3:** `suspected_product_bug` should likely be `true`; Rust's emulator tests show
  410/1007 reaching a Gateway-mode client, and AVAD is always Gateway.
- **G-DIAG-004-1:** `FaultInjectionGatewayModeTests.cs:1170` asserts 0 only on successful
  responses; it does not encode intent.
- **G-DIAG-006-2:** the premise "final attempt only" holds for Direct writes and Gateway; Direct
  reads already accumulate RU across replicas and retries (`Extensions.cs:64-81`, `StoreReader.cs:306`).
- **G-BATCH-003-1:** the note "Java validates op count client-side" is wrong; Java's
  `SinglePartitionKeyServerBatchRequest` also uses `Integer.MAX_VALUE`.
- **G-QUERY-002-2:** `existing_tests` is empty, but
  `OptimisticDirectExecutionQueryBaselineTests.cs:107-152` already pins the `InvalidOperationException`.
- **G-DIRECT-008-2:** the test exercises `StoreReader.ReadMultipleReplicaAsync`, not
  `QuorumReader`, and its mock returns a 410 that the real transport would throw.
- **G-OPTIONS-009-03 / B-OPTIONS-009:** the "1..50, unset → 50" statement is wrong at both
  `417ca338` and `04e7bfae`. The constant is 100 (`Constants.cs:25`); "50" is the in-range sample in
  `ConfigurationManagerBatchTests.cs:27`. It should read 1..100, unset → 100.
- **GAP-016-a:** the concept ref (`09-global-distribution.mdx` § Evidence limits) is generic;
  the docs have no hub-region content. Intent is documented in Azure/azure-cosmos-dotnet-v3#5648.
- **B-SESSION-004-G2:** the conflicting "Partition Merges" text (`16-session-tokens.mdx:514`)
  is inside the historical-reference block (`:130`).

## Per-gap triage

## G-QUERY-001-3 — QueryPartitionProvider finalizer crashes after failed construction

**Classification record:** behavior B-QUERY-001, risk 7, suspected_product_bug true, status open.

**Question for the decision-maker:** Should `QueryPartitionProvider` become safe to finalize after a failed constructor (lock assigned first and/or a null guard in `Dispose(bool)`), so a bad account `queryEngineConfiguration` cannot crash the process on the finalizer thread?

### Current .NET behavior
All lines below are at 04e7bfae. The file is unchanged since pin 417ca338, so the line numbers match the record.
- `Microsoft.Azure.Cosmos/src/Query/Core/QueryPlan/QueryPartitionProvider.cs:41` declares `private readonly object serviceProviderStateLock;`. The constructor validates its argument first: it throws `ArgumentNullException` at `:54` and `ArgumentException("queryengineConfiguration cannot be empty!")` at `:59`. It assigns the lock only at `:67`.
- The finalizer (`:393-396`) calls `Dispose(false)`. `Dispose(bool)` (`:427-449`) passes the `disposed` check (the field is still false), then runs `lock (this.serviceProviderStateLock)` at `:439`. Locking on `null` throws `ArgumentNullException`. An unhandled exception on the finalizer thread terminates the process.
- `GC.SuppressFinalize` is only called from the public `Dispose()` (`:70-74`). An object whose constructor threw is unreachable, so nothing suppresses its finalizer.
- **Trigger path (confirmed by static reading):**
  1. `DocumentClient.cs:803-807` lazily builds `new QueryPartitionProvider(this.accountServiceConfiguration.QueryEngineConfiguration)` at `:806`.
  2. That configuration comes from `CosmosAccountServiceConfiguration.cs:29` → `AccountProperties.cs:237`.
  3. `QueryStringToDictConverter` (`AccountProperties.cs:264-273`) returns an **empty** dictionary when the account response has no `queryEngineConfiguration`. The empty dictionary hits the throw at `:59`.
  4. The first query (`CosmosQueryClientCore.cs:135`, `:245`) observes the faulted lazy. A later GC runs the finalizer and crashes the process.
- Whether a real gateway can omit the field is **not verified**. The converter explicitly handles that case.
- Side finding: `DocumentClient.cs:1604-1607` calls `this.queryPartitionProvider.Value.Dispose()`. `AsyncLazy<T>` is a `Lazy<Task<T>>` (`Routing/AsyncLazy.cs:12`), so `.Value` is the `Task`. This disposes the Task, not the provider, which means a healthy provider's native handle is released only by the finalizer. This is inferred from the types and was not run.

### Concept docs
`src/content/docs/07-query-engine.mdx` § "Scoped native query execution" (line 43) describes the backend native query engine, not the SDK's ServiceInterop query-plan provider. The docs say **nothing** about provider lifetime, finalizers or construction failure.

### Cross-SDK compatibility matrix
| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | Native ServiceInterop provider. If the constructor throws, the finalizer locks on null and the process crashes. | `src/Query/Core/QueryPlan/QueryPartitionProvider.cs:54,59,67,393-396,439` |
| Java (ed606676) | N/A (feature absent). Query plan comes from the gateway; no JNI in the query package. | `implementation/query/QueryPlanRetriever.java:88`; `DocumentQueryExecutionContextFactory.java:163` |
| Python (cd74172) | N/A (feature absent). Query plan comes from the gateway. | `_cosmos_client_connection.py:3722`; `aio/_cosmos_client_connection_async.py:3791`; `_execution_context/execution_dispatcher.py:100` |
| Go (fe7b7eb) | N/A. Optional pluggable `QueryEngine` Go interface; no cgo found in azcosmos. | `queryengine/cosmos_query_engine.go:7-11`; `cosmos_query_request_options.go:49-51` |
| Rust (ae748ad) | Analogous native provider behind the `__internal_native_query_plan` feature. `QueryPlanProvider::new` returns `Result`, so no half-built object exists. There is no `Drop`; the handle lives for the process. The result is cached in a `OnceLock`. | `azure_data_cosmos_driver/src/query_plan_native/mod.rs:11-19,140-195`; `provider.rs:22-31,51-62` |

### Bug assessment
**Bug, high confidence.** This is a deterministic .NET object-lifetime defect: a finalizer touches a field that the constructor never initialized. The only unverified part is how often production accounts omit `queryEngineConfiguration`. When it happens, the outcome is a process crash, not a query error. Rust, the only peer with native interop, cannot reach this state by construction.

### Options
1. **(A) Initialize the lock first** (field initializer or the first constructor line). Trivial and with no API change. It fixes this crash and any future throw added before `:67`.
2. **(B) Null-guard `Dispose(bool)`** (`if (this.serviceProviderStateLock == null) return;`). Defense in depth that also protects against other partial-construction paths.
3. **(C) Validate in a static factory before allocating**, or call `GC.SuppressFinalize(this)` in a catch. Stronger, but the factory version touches the `DocumentClient` call sites.
4. **(D) Also fix `DocumentClient.cs:1606`** to dispose the provider (`.Value.Result` when `IsValueCreated` and the task completed successfully). This is a separate native-leak fix with a slightly larger blast radius.

### Recommendation
Do **(A) + (B)**. Both are local, risk-free changes that remove the crash. Track (D) as a separate follow-up. Close the gap with the record's proposed `FailedConstruction_FinalizerDoesNotThrow` test: construct with an empty configuration, catch the `ArgumentException`, then `GC.Collect(); GC.WaitForPendingFinalizers();`, and assert that no unhandled exception occurs. A subprocess or `AppDomain.UnhandledException` hook would make the test robust. No service-team input is needed. The query owner should confirm whether an empty config should instead fall back to a gateway query plan.

## G-CF-001-1 — Pull-model change feed: HasMoreResults stays true after a 400 MalformedContinuationToken

**Classification record:** behavior B-CHANGEFEED-001, risk 4, suspected_product_bug true, status partially-covered.

**Question for the decision-maker:** When a change feed iterator cannot start because its continuation is malformed, should it end iteration (`HasMoreResults == false` or throw), or keep reporting more results?

### Current .NET behavior

`ChangeFeedIteratorCore.cs:61-180` parses the continuation lazily. It throws `MalformedChangeFeedContinuationTokenException` for parse failures (62-68), version failures (70-78, 155-160), and RID mismatches (162-168). `hasMoreResults` starts as `true` (219). In `ReadNextInternalAsync` (256-276), when that failure converts to a `CosmosException` (`ExceptionToCosmosException.cs:39-43,152-175` → 400/MalformedContinuationToken), the method returns a 400 `ResponseMessage` without setting `hasMoreResults = false`. It sets the flag only when conversion fails (266). The lazy enumerator caches the failure, so each `ReadNextAsync` returns the same 400. A stream `while (HasMoreResults)` loop never ends. The typed `FeedIterator<T>` throws via `ReadFeedResponse.cs:59` `EnsureSuccessStatusCode`, but a caller that catches the exception and loops spins too. Later enumeration failures handle this correctly (292-305).

### Concept docs

`12-change-feed.mdx:64-75` treats continuation tokens as opaque checkpoints. No current doc covers malformed-token handling or the iterator's termination contract.

### Cross-SDK compatibility matrix

| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | Returns 400 on every call; `HasMoreResults` stays true | `ChangeFeedIteratorCore.cs:219,256-276` |
| Java (ed606676) | Throws `IllegalArgumentException` synchronously when the options are created; no iterator exists | `CosmosChangeFeedRequestOptions.java:301-307`; `ChangeFeedState.java:56-73`; `ChangeFeedStateDeserializer.java:41-56` |
| Python (cd74172) | Raises `ValueError` on the first fetch, which ends iteration | `change_feed_state.py:93-105,357-384`; `change_feed_iterable.py:99-123` |
| Go (fe7b7eb) | Silently drops an unparsable token and falls back to `FeedRange`; returns an error for a RID mismatch; makes a single call with no loop | `cosmos_container_change_feed.go:31-75` |
| Rust (ae748ad) | Returns 400 (or a serialization error) during planning, before an iterator exists | `continuation_token.rs:126-187,276-329`; `cosmos_driver.rs:4662,4749` |

### Bug assessment

Bug, with medium-high confidence. .NET is the only SDK that reports an error while still claiming more results. The `HasMoreResults` contract is the loop guard that the SDK documents. A deterministic client-side failure cannot become valid on retry, so leaving the flag true can only cause an infinite loop in idiomatic stream consumers.

### Options

- **A — Set `hasMoreResults = false` before returning the 400 in the 256-276 branch.** Pros: a minimal change consistent with lines 302-305; keeps the stream API's no-throw style. Cons: none significant. Blast radius: only callers who pass an invalid continuation.
- **B — Throw `CosmosException` (400) from `ReadNextAsync` for this case.** Pros: fails fast, like Java, Python, and Rust. Cons: the stream API normally returns error responses instead of throwing, so this is a behavior change. Blast radius: stream callers' error handling.
- **C — Validate the continuation eagerly in `GetChangeFeedStreamIterator`.** Pros: matches Java and Rust. Cons: larger refactor; changes when the exception surfaces. Blast radius: the factory methods' public contract.

### Recommendation

Option A. Add unit tests that cover garbage, an unknown version, and a RID mismatch, and assert that the first read returns 400/MalformedContinuationToken with `HasMoreResults == false`.

## G-CF-002-3 — 410/1007 CompletingSplit is terminal in ChangeFeedIteratorCore but treated as a split elsewhere

**Classification record:** behavior B-CHANGEFEED-002, risk 5, suspected_product_bug false, status open.

**Question for the decision-maker:** If a 410/1007 reaches the pull-model change feed iterator, should it refresh ranges and continue, as it does for 410/1002, or end iteration?

### Current .NET behavior

`FeedIteratorInternal.cs:23-28` treats only 429, 408, and 503 as retriable. `CrossPartitionRangePageAsyncEnumerator.cs:217-222` (`IsSplitException`) matches only 410/1002, so the split path at 107-125 never runs for 1007. As a result, `ChangeFeedIteratorCore.cs:292-312` sets `hasMoreResults = false` and returns the 410. Other paths treat 1007 like 1002: legacy `StandByFeedIteratorCore.cs:163`, `FeedRangeCompositeContinuation.cs:182`, CFP `ExceptionClassifier.cs:16`, and bulk/batch (`BulkExecutionRetryPolicy.cs:105`, `PartitionKeyRangeBatchExecutionResult.cs:32`). Direct mode retries 1007 in `Direct/src/Retry/GoneAndRetryWithRequestRetryPolicy.cs:393-406,461-462` and converts exhaustion to 503/21003, which the iterator treats as retriable. Gateway mode has no client-side handling for 1007. AVAD always uses Gateway mode.

### Concept docs

`02-gateway-layer.mdx:141,167,193,217` (historical section, per line 84) lists 1007 as retried with a partition key range refresh, and 503/21003 on exhaustion. `16-session-tokens.mdx:193` calls it "Transient. SDK retries after refreshing PKR map", and line 464 treats 1002 or 1007 as the split signal (historical). No source calls 1007 terminal.

### Cross-SDK compatibility matrix

| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | Pull model: terminal. Legacy, CFP, bulk, and Direct paths: split or retry | `CrossPartitionRangePageAsyncEnumerator.cs:217-222`; `ChangeFeedIteratorCore.cs:292-305` |
| Java (ed606676) | Change feed `handleFeedRangeGone` treats 1002 and 1007 alike (refresh, then retry) | `FeedRangeCompositeContinuationImpl.java:292-310`; `query/ChangeFeedFetcher.java:268-274` |
| Python (cd74172) | Change feed fetcher refreshes ranges on 1002 or 1007 | `_change_feed/change_feed_fetcher.py:142`; `exceptions.py:142-158` |
| Go (fe7b7eb) | Treats 410 with 1002, 1007, or 1008 alike; refresh and bounded retry | `cosmos_http_constants.go:118-131`; `cosmos_container_change_feed.go:343-362` |
| Rust (ae748ad) | `is_partition_topology_change` (1002, 1007, 1008) triggers topology handling; tests show the emulator gateway returns 410/1007 during a merge | `error/cosmos_status.rs:841-852`; `driver/dataflow/request.rs:237`; `tests/emulator_tests/hosted_emulator_ci.rs:410-470` |

### Bug assessment

Likely a latent bug, contrary to the record's `false`. Every peer and every other .NET path treats 1007 as a transient topology change, and the docs call it transient. Rust's emulator test shows that 410/1007 can reach a Gateway-mode client. A .NET pull-model consumer in Gateway mode, including every AVAD consumer, that hits a split or merge in progress would therefore end iteration for good. Confidence is medium: how often production Gateway surfaces 1007 to clients is not verified.

### Options

- **A — Extend `IsSplitException` to include 1007, with a bounded refresh.** Pros: matches all peers and the legacy .NET paths; small change. Cons: while the split is still completing, the refresh may return one child, so the existing `childRanges.Count <= 1` refresh path needs a retry cap or backoff. Blast radius: change feed and query cross-range enumerators.
- **B — Add 410/1007 to `IsRetriableException` (keep `HasMoreResults == true`; the caller retries).** Pros: minimal. Cons: no range refresh, so it may repeat until the split finishes; it also affects query and read feed. Blast radius: every `FeedIteratorInternal` user.
- **C — Document 1007 as terminal.** Pros: no code change. Cons: diverges from every peer and from the docs; breaks AVAD consumers in Gateway mode. Blast radius: none in code; users bear the risk.

### Recommendation

Option A, with a bounded retry or backoff for single-child refreshes. Then add the gap's proposed `CompletingSplit1007_IsNotTerminal` test, using 410/1002 as the negative control. Ask the Gateway team to confirm whether production surfaces 1007 to clients; that answer sets the priority, not the direction.

## G-BATCH-011-2 — Non-idempotent patch (Increment/Add) may double-apply on retry after a lost response

**Classification record:** behavior B-BATCH-011, risk 4, suspected_product_bug false, status open.

**Question for the decision-maker:** Should .NET exclude non-idempotent writes, especially patch, from retries after an ambiguous (sent but unacknowledged) failure, with an opt-in like Java and Python, or should it document the current retry-and-possibly-double-apply behavior?

### Current .NET behavior
Lines are at 04e7bfae; `ClientRetryPolicy.cs`, `CosmosHttpClientCore.cs` and the Direct `TransportClient.cs` are unchanged from 417ca338.

There is no patch-specific retry rule anywhere. A grep for `OperationType.Patch` in the retry policies, `HttpClient/`, `Direct/src/Retry/` and `Routing/` finds no matches. Patch is classified only as "not read-only".

**Direct/TCP transport** (`Microsoft.Azure.Cosmos/Direct/src/Transport/Rntbd/TransportClient.cs`):
- For a write, a transport error becomes Gone (and is safely retried) only `if (!ex.UserRequestSent)` (`:206-215`).
- If the request was sent, a timeout becomes `RequestTimeoutException` 408 (`:216-225`). Anything else becomes `ServiceUnavailableException` 503 (`:226-232`).

**HTTP data path** (`Microsoft.Azure.Cosmos/src/HttpClient/CosmosHttpClientCore.cs`):
- `IsSafeToRetry` returns true only for read-only or address requests (`:583-594`), so writes are not retried there on timeout or `HttpRequestException` (`:500`, `:532`).

**ClientRetryPolicy** (`Microsoft.Azure.Cosmos/src/ClientRetryPolicy.cs`):
- A **408** is not retried for writes; it only marks the partition range (`:501-526`).
- A **503** is retried (`:604-607` → `:834-870`). The policy declines only when the account is single-write **and** per-partition automatic failover (PPAF) is off (`:842-849`).
- So on multi-write accounts, or with PPAF, a patch that was sent and lost its connection is retried once in another region. **Inferred:** that retry can double-apply `Increment`/`Add`.
- The 503 branch does not distinguish SDK-generated 503s (transport) from service-returned 503s.

**Gateway mode** (`Microsoft.Azure.Cosmos/src/Handler/AbstractRetryHandler.cs:109-111`):
- An `HttpRequestException` is routed to `ClientRetryPolicy.ShouldRetryAsync`. That method (`:136-153`) retries any request, including writes, through `ShouldRetryOnEndpointFailureAsync`, which handles writes with zero delay on the first failover (`:698-707`).
- **Inferred:** if the exception occurs after the body was sent, for example a connection reset while reading the response, a patch can be replayed.

There is no public `NonIdempotentWriteRetries`-style option. A grep of `CosmosClientOptions.cs` finds no such option.

### Concept docs
`src/content/docs/17-status-codes-and-sdk-retries.mdx` notes that "A status alone does not determine retry behavior… operation, substatus, policy layer, budget" (line 33). § "410: identify the policy layer" (line 51) covers only .NET LeaseNotFound and JS bulk. The docs are **silent** on write idempotency, "request sent" classification and patch. `08-indexing-engine.mdx:505` lists Patch only as an operation type.

### Cross-SDK compatibility matrix
| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | No patch distinction. A sent write that fails with a transport error becomes 503 and is retried cross-region on multi-write or PPAF. A gateway `HttpRequestException` is retried for writes. There is no opt-out. | `Direct/src/Transport/Rntbd/TransportClient.cs:206-232`; `src/ClientRetryPolicy.cs:136-153,604-607,842-849` |
| Java (ed606676) | Opt-in `nonIdempotentWriteRetryOptions`. **Patch is always off unless enabled per request**, because client-wide settings are ignored for patch (operation default `false`). Gone after send and non-service 503 are not retried unless opted in. | `CosmosClientBuilder.java:901-937`; `CosmosAsyncContainer.java:2580-2585`; `implementation/RequestOptions.java:681-703`; `implementation/directconnectivity/GoneAndRetryWithRetryPolicy.java:208-218`; `implementation/ClientRetryPolicy.java:463-490` |
| Python (cd74172) | Opt-in `retry_write` / `RetryNonIdempotentWrites`. **The client-wide setting is ignored for Patch**; it must be set per request. Writes are not failed over without the opt-in. | `_request_object.py:99-108`; `_retry_utility.py:380-383`; `_service_response_retry_policy.py:48-49` |
| Go (fe7b7eb) | Writes retry on a network error only when it is provably `connectionErrorNotSent`. Writes whose context is done are non-retriable. There is no patch-specific rule, and none is needed. | `cosmos_client_retry_policy.go:219-226,354-374` |
| Rust (ae748ad) | `allows_ambiguous_outcome_retry`: Patch is retried only when the patch strategy classifies it `retry_safe`, and unresolved patches fail closed. 408 and non-503 5xx abort for unsafe operations. | `azure_data_cosmos_driver/src/models/cosmos_operation.rs:1403-1424`; `driver/pipeline/retry_evaluation.rs:753-775`; `driver/pipeline/patch_strategy.rs:35-40`; `driver/cosmos_driver.rs:2914-2926` |

### Bug assessment
**Undetermined, leaning Bug (medium confidence)** for multi-write, PPAF and gateway configurations. The code path that can replay a sent, unacknowledged patch is confirmed statically. The actual double-apply depends on the server having committed before the connection loss. That was **not reproduced**: it is a static reading, which doc 17 § "Evidence limits" (line 125) warns about. .NET is the only one of the five SDKs that replays sent non-idempotent writes without an opt-in. The other four explicitly protect patch.

### Options
1. **(A) Match Java/Python.** Don't retry writes after an ambiguous, sent failure: the 503 branch would skip `TransportGenerated503`/transport-origin 503s for writes, and the `HttpRequestException` branch would apply only to reads or not-sent requests. Add an opt-in `NonIdempotentWriteRetries` option with patch excluded from the client-wide default. This is a behavior change: multi-write users would see more 503s surfaced.
2. **(B) Narrow fix:** exclude only `OperationType.Patch` (and stored procedure execute) from ambiguous retries, similar to Rust's fail-closed rule. Smaller blast radius, but Create/Upsert keep their current behavior.
3. **(C) Document only:** state in the `PatchItemAsync` remarks that `Increment`/`Add` may be applied twice on multi-write/PPAF/gateway retries, and recommend a filter predicate or If-Match. No code risk, but the data-correctness hazard remains.

### Recommendation
Choose **(B) now and (A) as the roadmap**. Patch with `Increment`/`Add` is the only common operation where a replay silently corrupts data rather than surfacing a 409 or 412, and every peer guards it. Close the gap with the record's proposed `PatchRetryTests.LostResponsePatchRetryBehavior`: a mock transport applies the increment and then throws a sent transport error (503 via `UserRequestSent=true`) on a multi-write configuration, and the test asserts `n == 1` with the error surfaced. Add a gateway variant using `HttpRequestException`. The SDK owners need to confirm whether a service-returned 503 means "not processed", as Rust assumes at `retry_evaluation.rs:757-758`.

## G-DIAG-004-1 — `GetFailedRequestCount` counts only Direct store failures and ignores Gateway HTTP failures

**Classification record:** B-DIAG-004 · risk 4 · status partially-covered · suspected_product_bug **true** · proposed test `CosmosDiagnosticsUnitTests.FailedRequestCountGatewayAndExclusions` (`gap-classification.json`, id `G-DIAG-004-1`).

**Question for the decision-maker:** Should `CosmosDiagnostics.GetFailedRequestCount()` count failed Gateway (HTTP) attempts, using the same 404/0, 409/0, and 412/0 exclusions? Or should the public contract say it counts Direct (RNTBD) store responses only?

### Current .NET behavior
Pinned at dotnet `04e7bfae`. I found no diff in Diagnostics, Tracing, or Handler since pin `417ca338`.
- **Public API:** `src/Diagnostics/CosmosDiagnostics.cs:36-44` documents the method only as the "count of failed requests with cosmos service". It does not say Direct only and does not list the exclusions. The implementation returns `Summary.GetFailedCount()` (`src/Diagnostics/CosmosTraceDiagnostics.cs:152-160`; `src/Tracing/TraceSummary.cs:26,31-34,40-43`).
- **Only incrementing path:** `ClientSideRequestStatisticsTraceDatum.RecordResponse` (`src/Tracing/TraceData/ClientSideRequestStatisticsTraceDatum.cs:265-310`). It increments at lines 295-303 when the status is non-success and not 404/0, 409/0, or 412/0. Only the Direct store layer calls it: `Direct/src/Store/StoreReader.cs:327,446` and `ConsistencyWriter.cs:264,280`.
- **Gateway path:** `RecordHttpResponse` (`:422-452`) and `RecordHttpException` (`:454-485`) never increment. They are called from `src/HttpClient/CosmosHttpClientCore.cs:457,484`. **Confirmed:** Gateway-mode failures, including 429, 503, 408, and transport exceptions, always contribute 0.
- **Same exclusions elsewhere:** Telemetry uses the same set in `src/Telemetry/ClientTelemetryOptions.cs:95` and `src/Telemetry/NetworkDataRecorder.cs:136`.
- **Tests:** `FaultInjection/tests/FaultInjectionGatewayModeTests.cs:1164-1172` asserts 0 at line 1170. That helper runs only on successful responses; its callers are at lines 444 and 929. So the test **does not encode an intentional Gateway exclusion**, and the gap record overstates it. The Gateway `ValidateFaultInjectionRuleApplication` (`:1174-1215`) deliberately makes no assertion on the failed count. The Direct tests do assert the count (`FaultInjectionDirectModeTests.cs:1958-1966,1987`). `FaultInjectionMetadataTests.cs:161-163,464,537,573-574` states in comments that "GetFailedRequestCount() only counts failed direct (RNTBD) store responses", and line 592 asserts 0. That is test-local knowledge, not a public contract.

### Concept docs
At design-docs `2248410`, the docs say nothing about failed-request counting. A grep for "failed request count" or `GetFailedRequestCount` finds no matches. `11-request-units-throttling.mdx:58` notes only that "SDK retries may absorb responses before the application sees them". That point supports exposing attempt-level failure counts, but it does not specify mode.

### Cross-SDK compatibility matrix
| SDK | Failed-attempt count API | Gateway counted? | Exclusions | Evidence |
|---|---|---|---|---|
| .NET | `GetFailedRequestCount()` | **No** (Direct only) | 404/0, 409/0, 412/0 | cited above |
| Java | None. `isFailure()` reports the final status; per-attempt status is in `getRequestInfo()` | Yes, via per-attempt info | n/a | `CosmosDiagnosticsContext.java:530-536,762-790`; `ClientSideRequestStatistics.java:231,700` |
| Python | None. Status is logged per attempt | n/a | n/a | `_cosmos_http_logging_policy.py:418-436` |
| Go | `FailedRequestCount()`: "failed backend attempts" | **Yes** (Gateway only) | **None**: any status ≥400 plus transport errors | `diagnostics.go:69-76`; `trace_data.go:228-230,263`; `cosmos_client_retry_policy.go:250-251` |
| Rust | None. `is_failure()` reports the final status; `requests()` gives per-attempt records | Yes, via per-attempt records | n/a | `azure_data_cosmos_driver/src/diagnostics/diagnostics_context.rs:3251,3462-3470` |

### Bug assessment
**Yes. This is a medium-severity contract bug, confirmed by code reading.** The public method name and XML doc suggest that the count is independent of mode, but Gateway users always get 0. That is misleading for alerting built on this signal. Go, the only other SDK with an equivalent API, counts Gateway failures. Go also skips the exclusions, so no peer shares .NET's filter.

### Options
- **A. Count Gateway failures with the same exclusions.** Increment in `RecordHttpResponse` and `RecordHttpException`.
  - *Pros:* The count is consistent across modes and matches the API name and Go's intent.
  - *Cons:* Gateway users' counts rise from 0, which is an observable behavior change.
  - *Blast radius:* Gateway-mode users with count-based alerts or tests. The `FaultInjectionMetadataTests` comments and the assertion at line 592 need updates.
- **B. Document the current behavior only.** Update the XML doc and changelog to say "Direct RNTBD store responses only; excludes 404/0, 409/0, 412/0".
  - *Pros:* Zero risk.
  - *Cons:* Leaves a feature hole in Gateway mode.
  - *Blast radius:* None.
- **C. Do A under an opt-in flag or as a new API**, such as `GetFailedAttemptCount`.
  - *Pros:* No silent change.
  - *Cons:* Grows the API surface.

### Recommendation
**Do Option A (count Gateway failures with the same exclusions), add a changelog entry, and also do Option B's doc update.** The exclusion set is already the SDK-wide definition of "expected failures" (telemetry `ClientTelemetryOptions.cs:95`), so reusing it keeps Direct and Gateway consistent. Add the proposed unit test, and make it cover a Gateway 429, a Gateway 404/0 that is excluded, and an `HttpRequestException`. If compatibility review rejects any behavior change, ship Option B alone. *Inferred:* no shipped feature in this repo depends on Gateway reporting 0, but I did not check external consumers.

## G-DIAG-006-2 — After SDK retries, `response.RequestCharge` is sometimes cumulative and sometimes only the final attempt

**Classification record:** B-DIAG-006 · risk 5 · status partially-covered · suspected_product_bug **false** · concept refs `11-request-units-throttling.mdx#diagnose-demand-allocation-and-outcomes-separately` and `17-status-codes-and-sdk-retries.mdx#429-evaluate-the-wait-budget` · proposed test `ItemTests.RetriedOperationRequestChargeMatchesContract` (`gap-classification.json`, id `G-DIAG-006-2`).

**Question for the decision-maker:** After SDK retries (429, 404/1002 cross-region, 503 failover), should `ResponseMessage.Headers.RequestCharge` and `ItemResponse.RequestCharge` report the final attempt's RU, or the sum across all attempts? Whichever you choose, should it be the same in Direct and Gateway mode, and for reads and writes?

### Current .NET behavior
This section is based on code reading at `04e7bfae`; I did not verify it at runtime.
- **Retries reuse one request.** `src/Handler/AbstractRetryHandler.cs:91-107` loops and re-invokes the callback with the same `RequestMessage`. `src/Handler/RequestMessage.cs:266-305` caches a single `DocumentServiceRequest`, so every SDK retry shares one `RequestContext`. Retries are driven by `ClientRetryPolicy.cs:598` (404/1002) and the throttle policy.
- **Final response headers.** `TransportHandler.cs:174-176` passes `RequestContext.RequestChargeTracker` to `ToCosmosResponseMessage`. `src/Util/Extensions.cs:64-81` overwrites the `x-ms-request-charge` header with `tracker.TotalRequestCharge` when the tracker exists and the header value is smaller.
- **Where the tracker is set and fed.** The tracker is created lazily only in `Direct/src/Store/ConsistencyReader.cs:192-195` and `ConsistencyWriter.cs:185-187`. It is never reset; the only other assignment is a clone at `DocumentServiceRequestContext.cs:270`. It is fed only by Direct reads, in `StoreReader.cs:306` (every replica result, including failures) and `:452` (primary).

Result (inferred):
- **Direct reads:** the charge is **cumulative** across all replica reads *and* all SDK retries, including attempts that hit 429 or 404/1002.
- **Direct writes:** the tracker exists but is never fed, so the charge is the **final attempt** only.
- **Gateway:** there is no tracker, so the charge is the **final attempt** only.

So the record's premise of "final attempt only" is true only for some paths. The current contract depends on mode and operation type.

### Concept docs
- `11-request-units-throttling.mdx:92-96` (§ Diagnose demand, allocation, and outcomes separately) says to correlate request and throttling observations. `:58` warns that SDK retries can absorb 429s before the application sees them.
- `17-status-codes-and-sdk-retries.mdx:74-95` (§ 429: evaluate the wait budget) describes the retry and budget decision only.

Neither doc defines how the SDK should aggregate charges across retries. On the charge contract, the docs are **silent**.

### Cross-SDK compatibility matrix
| SDK | Response charge after retries | Total across attempts available? | Evidence |
|---|---|---|---|
| .NET | Mixed: Direct reads cumulative; writes and Gateway use the final attempt | No dedicated API; per-attempt values are in the trace | cited above |
| Java | Final attempt (inferred). Each retry builds a new `RxDocumentServiceRequest`, so the tracker spans one attempt's replicas only | `getTotalRequestCharge()` says "across all retries" but is fed by the final response's charge, so the doc and implementation likely disagree (inferred) | `RxDocumentClientImpl.java:4232-4264`; `ConsistencyReader.java:193-194`; `StoreReader.java:809-811`; `CosmosDiagnosticsContext.java:415-420,560-602`; `DiagnosticsProvider.java:701,920` |
| Python | Final attempt | No | `_retry_utility.py:128-186`; `_cosmos_client_connection.py:2986-2993` |
| Go | Final attempt | No | `cosmos_response.go:28-52`; `cosmos_client_retry_policy.go:250-251,319` |
| Rust | Final attempt's headers (`build_cosmos_response`). Exception: the patch flows overwrite the header with the diagnostics total | **Yes.** `total_request_charge()` is the exact sum over all attempts, even after compaction | `operation_pipeline.rs:2940-2957`; `patch_handler.rs:430,549,866`; `diagnostics_context.rs:2212-2216,3061-3068` |

### Bug assessment
**Partially, which disagrees with the record's `suspected_product_bug: false`.** None of the SDKs settles which semantic is correct, so neither choice is strictly a bug. But .NET is internally inconsistent: the same retried read reports different RU depending on connection mode, and reads differ from writes. That inconsistency is a low-to-medium product defect. The practical effect is small, because 429 and 404/1002 attempts usually charge about 0 RU.

### Options
- **A. The response reports the final attempt everywhere, and a new diagnostics total sums all attempts** (the Rust model).
  - Stop folding the tracker into the response in `Extensions.cs:64-81`, or limit it to the replicas of the final attempt.
  - Add `CosmosDiagnostics.GetTotalRequestCharge()`.
  - *Pros:* Matches Java, Python, Go, and Rust for the response field, and gives users an explicit total for billing.
  - *Cons:* Direct-read RU values change.
  - *Blast radius:* Direct-mode read RU metrics.
- **B. The response reports the cumulative sum everywhere.** Feed the tracker on Gateway and write paths.
  - *Pros:* Reflects billed RU.
  - *Cons:* Diverges from every peer, and Gateway and write RU values rise.
- **C. Document the current mixed behavior.**
  - *Pros:* Zero risk.
  - *Cons:* Locks in an inconsistency.

### Recommendation
**Do Option C now. Then pursue Option A in a separate design review.**
- **Option C:** Document that Direct reads aggregate across replica reads and retries, and that Gateway and writes report the final attempt. Pin that behavior with the proposed in-memory test for a 404/1002 retry and a 429 retry, run in both modes.
- **Option A:** Add a `GetTotalRequestCharge()` diagnostics API (exact sum, as in Rust) and eventually normalize the response charge to the final attempt. This also exposes Java's likely doc/implementation mismatch in `getTotalRequestCharge`, which should go to the Java team.
- **Before changing anything:** Confirm the Direct-read cumulative behavior with a runtime test. I inferred it from code reading only.

## G-QUERY-002-2 — ODE continuation resumed after split throws InvalidOperationException

**Classification record:** behavior B-QUERY-002, risk 3, suspected_product_bug false, status open.

**Question for the decision-maker:** When an Optimistic Direct Execution (ODE) continuation token now spans more than one physical partition after a split, should the SDK resume transparently through the parallel pipeline, or at least surface a `CosmosException` 400 instead of a raw `InvalidOperationException`?

### Current .NET behavior
Lines are at 04e7bfae and are unchanged from 417ca338.
- In `Microsoft.Azure.Cosmos/src/Query/Core/Pipeline/CosmosQueryExecutionContextFactory.cs`, `TryGetTargetRangeOptimisticDirectExecutionAsync` (`:752-820`) detects an ODE token (`:760-761`). That token forces the ODE path regardless of client settings (`:765-769`).
- If the token's range now maps to more than one range, the method throws at `:816`:
  ```csharp
  throw new InvalidOperationException("Execution of this query cannot resume using Optimistic Direct Execution continuation token due to partition split. Please restart the query without the continuation token.");
  ```
  The callers are at `:163` and `:275`.
- `CatchAllQueryPipelineStage.cs:39-47` converts exceptions only through `ExceptionToCosmosException.TryCreateFromException` (`ExceptionToCosmosException.cs:20-60`). That helper does not map a bare `InvalidOperationException` without an inner exception, so it is rethrown (`CatchAllQueryPipelineStage.cs:43`; the same pattern is at `QueryIterator.cs:263-268`). The caller therefore sees a non-Cosmos exception.
- By contrast, a malformed continuation token becomes a `CosmosException` 400 with substatus MalformedContinuationToken (`ExceptionToCosmosException.cs:114-125`).
- A split that happens **mid-execution** is already handled transparently. `Pipeline/OptimisticDirectExecution/OptimisticDirectExecutionQueryPipelineStage.cs:101-103` switches to the fallback pipeline, and `UnwrapContinuationToken` (`:110-119`) turns the ODE token into a parallel continuation. This works because `OptimisticDirectExecutionContinuationToken.cs:47-57` wraps a `ParallelContinuationToken`.
- Transparent resume is therefore mechanically available but not wired up at `:816`. This is an inference from the code; no prototype was built.
- Record discrepancy: `existing_tests` is listed as empty, but `tests/Microsoft.Azure.Cosmos.Tests/Query/OptimisticDirectExecutionQueryBaselineTests.cs:107-152` already pins the `InvalidOperationException` (catch at `:147`, message check at `:149`).

### Concept docs
- `src/content/docs/04-partitioning.mdx` § "Feed scopes are SDK-specific" (line 69): keep continuation tokens unchanged and follow the SDK contract; there is no blanket guarantee.
- § "Split semantics in these terms" (lines 217-224), items 4-5: existing FeedRange tokens remain valid and the SDK re-resolves them; in-flight 410 PKRangeGone is refreshed and retried.
- The docs are **silent** on ODE. The general principle is that a split re-resolves and does not break.

### Cross-SDK compatibility matrix
| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | ODE token resumed after a split throws a raw `InvalidOperationException`. A mid-run split falls back transparently. | `CosmosQueryExecutionContextFactory.cs:816`; `OptimisticDirectExecutionQueryPipelineStage.cs:101-119` |
| Java (ed606676) | N/A (ODE absent: no "optimistic direct" match). Cross-partition document producers handle split/merge transparently. | `implementation/query/DocumentProducer.java:231-279,350` |
| Python (cd74172) | N/A (ODE absent). Repairs document producers on split. | `_execution_context/non_streaming_order_by_aggregator.py:59-60,100`; `hybrid_search_aggregator.py:277,426` |
| Go (fe7b7eb) | N/A (ODE absent). `NewQueryItemsPager` requires a partition key; no split handling found in the query-engine path. | `cosmos_container.go:649`; `cosmos_container_query_engine.go` (Not verified further) |
| Rust (ae748ad) | N/A (ODE absent). Driver dataflow splits work on topology change. | `azure_data_cosmos_driver/src/driver/dataflow/request.rs:267-270,435`; `context.rs:36-60` |

### Bug assessment
**Not a bug (no data corruption), but adjacent to an API-contract inconsistency, with medium confidence.** The failure is loud and the message is correct. However, it bypasses the `CosmosException` contract that callers rely on for retry and diagnostics. It also contradicts the docs' "tokens survive splits" principle and the SDK's own mid-run fallback. Every peer that resumes after a split does so transparently.

### Options
1. **(A) Map to `CosmosException` 400** with a dedicated or MalformedContinuationToken substatus. Small change. Callers that catch `CosmosException` work, but users must still restart the query. The existing test must be updated.
2. **(B) Resume transparently.** At `:816`, unwrap the ODE token to its parallel continuation and create the fallback pipeline, reusing `:101-119`. This matches the doc semantics and all peers. It needs care for queries that require distribution: ODE tokens are only kept when that is false (`OptimisticDirectExecutionQueryPipelineStage.cs:91-96`), which suggests the unwrap is sound.
3. **(C) Keep the current behavior and document it** in the ODE docs and the `QueryRequestOptions.EnableOptimisticDirectExecution` remarks. No code risk, but the inconsistency remains.

### Recommendation
Choose **(B)**, with (A) as a fallback if the query team rejects transparent resume. Close the gap by replacing the assertion in `OptimisticDirectExecutionQueryBaselineTests.cs:107-152` with a split-then-resume test: the ODE token is taken on one range, the range is split into two, and the resumed query must return the remaining documents with no duplicates or omissions. The query-pipeline owner needs to confirm that `UnwrapContinuationToken` is valid for tokens persisted across process boundaries.

## G-OPTIONS-007-01 — Shallow `CosmosClientOptions.Clone` shares `ApplicationPreferredRegions` / `CustomHandlers` with the caller

**Classification record:** behavior B-OPTIONS-007, risk 4, suspected_product_bug false, status partially-covered.

**Question for the decision-maker:** Should `CosmosClient.ClientOptions` be a deep snapshot (so caller-side mutation of `ApplicationPreferredRegions`/`CustomHandlers` after construction is invisible), or should the docs be narrowed to say only routing/pipeline are snapshotted?

### Current .NET behavior
All lines are identical at pin 417ca338 (`git diff --stat 417ca338 04e7bfae` is empty for `CosmosClientOptions.cs`, `CosmosClient.cs`, `ClientContextCore.cs`).

- `Clone()` is a plain `MemberwiseClone` (`Microsoft.Azure.Cosmos/src/CosmosClientOptions.cs:1307-1311`). `ApplicationPreferredRegions` is a settable `IReadOnlyList<string>` (`:209`); `CustomHandlers` is a get-only `Collection<RequestHandler>` created in the ctor (`:97`, `:358`). Both references are therefore shared between caller and clone.
- The client clones once at construction (`Microsoft.Azure.Cosmos/src/Resource/ClientContextCore.cs:78`, `:131`, `:769-777`) and exposes that clone as `CosmosClient.ClientOptions` (`Microsoft.Azure.Cosmos/src/CosmosClient.cs:610`), whose remark says "Modifying any options after the client has been created has no effect on the existing client instance" (`CosmosClient.cs:609`). `CosmosClientBuilder.WithApplicationPreferredRegions` stores the caller's list by reference (`Microsoft.Azure.Cosmos/src/Fluent/CosmosClientBuilder.cs:306-309`).
- **Routing is snapshotted (confirmed).** `GetConnectionPolicy` projects the list with `.Select(...).ToList()` (`CosmosClientOptions.cs:1357-1362`), and `ConnectionPolicy.SetPreferredLocations` copies element-by-element into its own `ObservableCollection` (`Microsoft.Azure.Cosmos/src/ConnectionPolicy.cs:81-92`). Mutating the caller's list after construction cannot change `PreferredLocations`.
- **Pipeline is snapshotted (confirmed).** Custom handlers are linked into the chain once at `Build()` (`Microsoft.Azure.Cosmos/src/Handler/ClientPipelineBuilder.cs:167-172`, invoked from `ClientContextCore.cs:137-147`); later `Add`s to the collection do not alter the chain.
- **Only the options view leaks.** `client.ClientOptions.ApplicationPreferredRegions` and `.CustomHandlers` alias caller state, and `ClientConfigurationTraceDatum` passes the live list into `ConsistencyConfig` (`Microsoft.Azure.Cosmos/src/Tracing/TraceData/ClientConfigurationTraceDatum.cs:28-30`), which stores the reference (`ConsistencyConfig.cs:22`) though it formats its string once (`:28`, `:51-58`). Net effect: diagnostics/introspection may disagree with actual routing after a caller mutation.

### Concept docs
cosmosdb-design-docs @ 22484103 is silent on option cloning/snapshot semantics. `src/content/docs/09-global-distribution.mdx` § "Scoped multi-write eligibility" (l.44-63) only covers the multi-write predicate; the "Key Classes" table mentions that `GlobalEndpointManager` handles preferred locations (l.125) without any lifecycle contract. No grep hits for clone/snapshot/defensive-copy wording on preferred regions.

### Cross-SDK compatibility matrix
| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | Routing + pipeline snapshotted; `ClientOptions` view shares caller list/collection | `CosmosClientOptions.cs:1307-1311`, `:1357-1362`; `ConnectionPolicy.cs:81-92` |
| Java (ed606676) | Builder and `ConnectionPolicy` keep caller's `List` by reference; `LocationCache` copies at construction, but `GlobalEndpointManager.getEffectivePreferredRegions` reads the live list | `CosmosClientBuilder.java:821-822`, `:1357`; `implementation/ConnectionPolicy.java:486-488`; `implementation/routing/LocationCache.java:85-87`; `implementation/GlobalEndpointManager.java:562-566` |
| Python (cd741724) | Caller list stored by reference and re-read by the location cache on each update — caller mutation can affect routing | `cosmos_client.py:101`; `_location_cache.py:596-597`, `:620-622` |
| Go (fe7b7eba) | Slice shared (documented); GEM keeps it and passes it to every `locationCache.update` | `cosmos_client.go:87`, `:243-247`; `cosmos_global_endpoint_manager.go:86`, `:398-402`; `cosmos_location_cache.go:92-100` |
| Rust (ae748ad6) | `Vec<Region>` moved by value into driver options; caller cannot mutate after build (ownership) | `azure_data_cosmos/src/options/routing_strategy.rs:46`; `clients/cosmos_client_builder.rs:400-403`; `azure_data_cosmos_driver/src/options/driver_options.rs:226` |

### Bug assessment
**Bug-adjacent (doc/contract accuracy), not a routing bug — high confidence.** Agrees with the record's `suspected_product_bug: false`: the record's hypothesis that `GetConnectionPolicy` copies regions is confirmed. The defect is that the `CosmosClient.ClientOptions` remark over-promises: the returned object can reflect later caller mutations of reference-typed members, and diagnostics read that aliased list. .NET is already stricter than Java/Python/Go for actual routing.

### Options
1. **(A) Deep-copy reference collections in `Clone()`** (`ApplicationPreferredRegions` → new read-only list; `CustomHandlers` → new `Collection` with the same handler instances). Pros: makes the remark literally true; tiny change. Cons: callers who (unsupportedly) relied on aliasing to "see" their edits in `ClientOptions` lose that; handler instances are still shared (unavoidable). Blast radius: low; `Clone` is internal.
2. **(B) Doc-only: narrow the remark** to "routing and request pipeline are captured at construction; reference-typed members of this object may reflect the caller's instances." Pros: zero behavior change. Cons: codifies a surprising aliasing; diagnostics may still show stale/mutated regions.
3. **(C) Do nothing; pin current behavior in a test.** Cons: test would assert an inconsistency with the doc.

### Recommendation
**(A)** — routing is already snapshotted, so deep-copying the two collections only aligns the introspection/diagnostics view with real behavior and with the documented contract; Rust's ownership model is the closest peer analogue. Then add the record's proposed `CosmosClientOptionsUnitTests.ReferenceMembersAfterConstructionFollowDocumentedSnapshotSemantics`: mutate the caller list (`Add`, `Clear`) and assert both `DocumentClient.ConnectionPolicy.PreferredLocations` and `client.ClientOptions.ApplicationPreferredRegions` remain `[West US, East US]`, plus a `CustomHandlers.Add` case. Owner sign-off from the .NET SDK API owners is needed since `ClientOptions` is public surface.

## G-OPTIONS-009-03 — `AZURE_COSMOS_MAX_OPERATIONS_IN_BATCH_REQUEST` range: acceptance criterion says 1..50, SDK enforces 1..100

**Classification record:** behavior B-OPTIONS-009, closure class `unit` (added at the coordinator's request after a targeted run), risk 2, suspected_product_bug false, status partially-covered. The record expects `'51'` to throw "between 1 and 50" and unset to return 50.

**Question for the decision-maker:** Is the SDK wrong to default to and cap at 100, or is the "50" acceptance criterion stale?

### Current .NET behavior
- The env var applies only to the **bulk** executor (`AllowBulkExecution`). `BatchAsyncContainerExecutorCache.cs:39` passes `ConfigurationManager.GetMaxOperationsInDirectModeBatchRequest()` as `maxServerRequestOperationCount`. The `TransactionalBatch` path does not read it; it has no client-side limit (see [G-BATCH-003-1](#g-batch-003-1--transactional-batch-100-op--2-mb-limits-are-enforced-only-by-the-service)).
- `ConfigurationManager.cs:249-271`: if unset, return `Documents.Constants.MaxOperationsInDirectModeBatchRequest`. Non-integers throw `ArgumentException`. `parsedValue <= 0 || parsedValue > Constants.MaxOperationsInDirectModeBatchRequest` throws "must be between 1 and {constant}". The value is cached in a `Lazy<int>` (`PublicationOnly`, `:242-247`), so a failed read is retried.
- `Direct/src/ServiceModel/Constants/Constants.cs:24-25`: `// This should match maxBatchOperationsPerRequest from Server settings.xml` then `MaxOperationsInDirectModeBatchRequest = 100`. A `git log -S` over the constant shows only `f2a1be8f0` (PR #6070, which added the env var) and `cd545e681` (#6154, which moved Direct source into the repo with the value 100). The constant has never been 50 in this repo's history.
- PR #6070's changelog (`changelog.md:179,185`, 3.62.1 and 3.63.0-preview.1) says the variable configures the count "up to the service limit". The env var can only **lower** the bulk batch size.
- The only existing test, `ConfigurationManagerBatchTests.cs:14-34`, sets `"50"` and asserts it returns 50. That is an in-range sample, not the upper bound. It appears to be where the record's "50" came from. The behavior statement in `behaviors/options.json` (B-OPTIONS-009) claims "SDK source ConfigurationManager … at pin" as its authority, but the source at pin `417ca338` is identical and also says 100.
- The coordinator's targeted run (.NET 6) observed a default and upper bound of 100, with 51 accepted. This matches the source.

### Concept docs
`cosmosdb-design-docs@22484103` has **no** transactional-batch or bulk operation-count limit. A search of all `NN-*.mdx` for batch/bulk limits found only `16-session-tokens.mdx:805` (bulk vs region-scoped tracking), which is unrelated. The authoritative public source is Microsoft Learn, [Service quotas and default limits](https://learn.microsoft.com/azure/cosmos-db/concepts-limits) § Per-request limits: "Maximum number of operations in a transactional batch: 100". The docs repo should gain this (see the recommendation).

### Cross-SDK compatibility matrix
| SDK | Behavior | Citation |
|---|---|---|
| .NET (04e7bfae) | Bulk batch size defaults to 100; the env var may only lower it (1..100); 101 is rejected. | `ConfigurationManager.cs:249-271`; `Direct/src/ServiceModel/Constants/Constants.cs:24-25` |
| Java (ed606676) | Same ceiling. `MAX_OPERATIONS_IN_DIRECT_MODE_BATCH_REQUEST = 100`. The bulk default initial and max micro-batch sizes are 100. `CosmosBulkExecutionOptions.setMaxMicroBatchSize` does not throw; larger values are **silently clamped** to 100. | `implementation/batch/BatchRequestResponseConstants.java:14`; `implementation/CosmosBulkExecutionOptionsImpl.java:35,38,130-132`; `implementation/batch/PartitionScopeThresholds.java:81-83`; `implementation/batch/BulkExecutorUtil.java:52` |
| Python (fc29913) | N/A — no bulk executor (search for `bulk` in `azure/cosmos/*.py` finds only a header-constant comment). `execute_item_batch` has no client-side count limit. | `container.py:1579`; `http_constants.py:89` |
| Go (fe7b7eba) | N/A — no bulk executor (the only `bulk` hit is a doc comment). Transactional batch checks only for an empty batch. | `cosmos_container.go:795` |
| Rust (ae748ad6) | N/A — no bulk executor in the SDK. The in-memory emulator models the **service** limit as 100 operations / 2 MB and returns 400 for 101. | `azure_data_cosmos_driver/src/in_memory_emulator/operations.rs:4437-4461` |

Every source that encodes the limit uses 100: .NET, Java, the Rust emulator model, and the public service quota. None uses 50.

### Bug assessment
**Not an SDK bug; the acceptance criterion is stale or mis-derived (high confidence).** The SDK value matches the documented service limit and the inline server-settings note. Lowering the cap to 50 would halve bulk batch size for every customer without any service-side reason. The record should be corrected. The test gap itself (range checks are untested) is still real.

### Options
1. **(A) Correct the criterion to 1..100.** `'0'`, `'-1'` and `'101'` throw "between 1 and 100"; `'51'` and `'100'` are accepted; unset returns 100. Better still, assert against `Documents.Constants.MaxOperationsInDirectModeBatchRequest` so the test follows the constant.
2. **(B) Change the SDK cap to 50.** Not supported by any evidence. It would be a throughput regression and a behavior change for anyone who set 51-100.
3. **(C) Add an explicit "lower only" contract.** Document in the `ConfigurationManager` XML doc and the changelog that the variable can reduce, not raise, the bulk batch size, and that the ceiling is the service limit. Pair this with A.

### Recommendation
**A + C.** Fix the B-OPTIONS-009 statement and the G-OPTIONS-009-03 `behavior_to_assert` in `gap-classification.json` (owner session) to use 100. Then implement the proposed `GetMaxOperationsInDirectModeBatchRequest_RangeValidated` test with rows `0`, `-1`, `101` (throw) and `1`, `51`, `100`, unset (accept), using the constant rather than a literal. Separately, consider adding the 100-operation / 2 MB batch limit to `cosmosdb-design-docs` (`11-request-units-throttling.mdx` or `17-status-codes-and-sdk-retries.mdx`) with a Learn citation, so later criteria have a canonical source.

## B-SESSION-004-G2 — Session token for merge-target ranges: all-max merge of parent tokens

**Classification record:** behavior B-SESSION-004, risk 5, suspected_product_bug false, status open.

**Question for the decision-maker:** When a request targets a range that has no cached session token but has parents (split child or merge target), should the SDK send a single token whose components are the MAX across all parents, re-keyed to the target range, or send the parents' tokens unmodified?

### Current .NET behavior

Gateway: `SessionContainer.cs:147-179` (`ResolvePartitionLocalSessionTokenForGateway`) walks `Parents` from last to first, calls `parentSessionToken.Merge(sessionToken)` (comment at 166: "generate a token with both parent's max LSNs"), and returns `<childId>:<merged>` (174). `GatewayStoreModel.cs:460` calls it. Direct: `Direct/src/Session/SessionTokenHelper.cs:157-184` performs the same parent merge; `125-149` unions parents when converting a global token. `GatewayStoreModelTest.cs:1407-1465` asserts the all-max token for `Parents {parent, parent2}` (1451). No changes between 417ca338 and 04e7bfae.

### Concept docs

`16-session-tokens.mdx:130` marks the deep-dive content as "Historical reference… not revalidated guidance". Inside it, "Partition Merges" (line 514) says the SDK "must not merge the two source partition tokens" and should send them as-is, with a WRONG/CORRECT example. Lines 211 and 293-301 describe component-wise MAX merging for the *same* range; `05-replication-consistency.mdx:402` describes the same thing. No current, revalidated doc covers merge-target tokens.

### Cross-SDK compatibility matrix

| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | All-max merge of parents, re-keyed to target | `SessionContainer.cs:147-179`; `Direct/src/Session/SessionTokenHelper.cs:157-184` |
| Java (ed606676) | Same; comment matches .NET | `SessionTokenHelper.java:94-120,178-206,208-268`; `RxGatewayStoreModel.java:1383-1386` |
| Python (cd74172) | Same, using `VectorSessionToken.merge` | `_session.py:107-117,384-400` |
| Go (fe7b7eb) | N/A: no session container; passes through only the user's `SessionToken` | `cosmos_item_response.go:25`; `cosmos_query_request_options.go:68-69` |
| Rust (ae748ad) | Same; test expects `0:…,1:…` → `2:1#110#1=90#2=100` | `driver/routing/session_container.rs:254-296,299-338,518-541` |

### Bug assessment

Not a bug in .NET relative to peers: all four SDKs with session caches use the same algorithm. The only contrary source is historical and not revalidated. Sending the max of both parents is at least as strict as either parent, so the main risk is extra waits or `1002` read-session-not-available if the target does not reflect the max of both parents. That depends on service merge semantics that code reading cannot verify.

### Options

- **A — Keep the all-max merge; update doc 16.** Pros: matches all SDKs and existing tests; no product change. Cons: relies on unconfirmed service semantics. Blast radius: documentation only.
- **B — Send the parents' tokens unchanged, as the historical doc says.** Pros: follows the doc text. Cons: changes the wire format in four SDKs; the service may reject or misroute tokens for ranges other than the target. Blast radius: every session-consistency read after a split or merge, in all SDKs.
- **C — Get the service team's answer first, then choose A or B.** Pros: settles the question with authority. Cons: delays the test.

### Recommendation

Option C, defaulting to A. Ask the Cosmos backend or session team whether a merge target accepts a max-merged token keyed by the target ID. If they confirm, correct the "Partition Merges" section in doc 16 and keep `GatewayStoreModelTest.cs:1407` as the contract test. Change the SDKs only if the service rejects the merged form, and then change all of them together.

## G-CF-006-1 — AllVersionsAndDeletes with Beginning or StartTime: client-side validation vs passthrough of the service 400

**Classification record:** behavior B-CHANGEFEED-006, risk 3, suspected_product_bug false, status partially-covered.

**Question for the decision-maker:** Should the pull model reject AllVersionsAndDeletes (AVAD) with `ChangeFeedStartFrom.Beginning()` or `Time(...)` on the client, or keep sending the request and surfacing the service's 400?

### Current .NET behavior

The pull model does no validation. `ContainerCore.cs:338-356` builds the iterator. `ChangeFeedModeFullFidelity.cs:13-22` forces Gateway mode and sets `A-IM: Full-Fidelity Feed`. The service's 400 is non-retriable, so the iterator ends (`ChangeFeedIteratorCore.cs:302-305`). The emulator test `ChangeFeedIteratorCoreTests.cs:776-795` asserts the service 400 for Beginning. The change feed processor (CFP) does validate: `ChangeFeedProcessorBuilder.cs:136-138,158-160` and `ChangeFeedProcessorCore.cs:66-82` throw `InvalidOperationException`. The public docs (`ChangeFeedMode.cs:43-56`) mention a 400 only for starts outside the retention window.

### Concept docs

Only the historical table in `12-change-feed.mdx:144` mentions full fidelity. No doc covers which start modes AVAD allows or where they are validated.

### Cross-SDK compatibility matrix

| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | Pull model passes the request through to a service 400; the CFP validates on the client | `ContainerCore.cs:338-356`; `ChangeFeedProcessorBuilder.cs:136-160` |
| Java (ed606676) | Validates on the client: `IllegalStateException` unless the start is Now or a continuation | `CosmosChangeFeedRequestOptionsImpl.java:309-336`; `ChangeFeedStartFrom*Impl.supportsFullFidelityRetention` (Beginning, PointInTime, and Legacy return false) |
| Python (cd74172) | Validates on the client: `ValueError` for `is_start_from_beginning` or `start_time != "Now"` | `_change_feed/change_feed_utils.py:106-118`; `container.py:703` |
| Go (fe7b7eb) | N/A: no AVAD mode; A-IM is always Incremental Feed | `cosmos_change_feed_request_options.go:56-60`; `cosmos_http_constants.go:26,104` |
| Rust (ae748ad) | Passes through by design ("the service gates this and returns a 400") | `container_client.rs:1398-1409`; `options/change_feed.rs:28-51` |

### Bug assessment

Not a bug. The result is correct either way because the service rejects the request. The peers split 2–2 (Java and Python validate; .NET and Rust pass through). Passing through spends one round trip but lets the service relax the rule later without an SDK release.

### Options

- **A — Keep passing through; document the 400 in the `ChangeFeedMode.AllVersionsAndDeletes` XML docs and add an in-memory test.** Pros: no behavior change; future-proof; matches Rust. Cons: errors appear late, at the first read. Blast radius: documentation and tests only.
- **B — Add client-side `ArgumentException` validation like Java and Python.** Pros: fails fast; consistent with the .NET CFP. Cons: becomes a breaking change if the service later supports Beginning; duplicates the service rule. Blast radius: `GetChangeFeed*Iterator` calls that would already fail.

### Recommendation

Option A. Add a unit test with a fake container that returns 400 and assert one 400 response with `HasMoreResults == false`. Extend the `AllVersionsAndDeletes` remarks to cover Beginning and Time.

## G-BATCH-003-1 — Transactional batch 100-op / 2 MB limits are enforced only by the service

**Classification record:** behavior B-BATCH-003, risk 2, suspected_product_bug false, status open.

**Question for the decision-maker:** Should the SDK validate the transactional batch limits (100 operations, about 2 MB) client-side, or keep relying on the service's 400/413 and document that?

### Current .NET behavior
Lines are at 04e7bfae; there are no Batch source changes since 417ca338.
- `Microsoft.Azure.Cosmos/src/Batch/SinglePartitionKeyServerBatchRequest.cs:20-28` constructs the request with `maxBodyLength: int.MaxValue` and `maxOperationCount: int.MaxValue` (`:23-24`).
- `ServerBatchRequest.cs:99-104,137` enforces limits only when they are finite, so nothing is truncated or rejected locally.
- `BatchExecutor.cs:42-68` calls `EnsureValid` (`:46`), creates the request (`:56`) and sends it once (`:87-102`).
- `BatchExecUtils.cs:76-136` (`EnsureValid`/`IsValid`) rejects only zero operations, unsupported If-Match/If-None-Match options, and EPK/PK mismatches. There is **no** count or size check.
- Bulk (not batch) uses `ConfigurationManager.GetMaxOperationsInDirectModeBatchRequest()` (`BatchAsyncContainerExecutorCache.cs:36-40`; `Util/ConfigurationManager.cs:199,249-262`).
- The public XML docs link to the limits page (`TransactionalBatch.cs:111,249,281`).
- Emulator tests already observe the server results: `tests/Microsoft.Azure.Cosmos.EmulatorTests/Batch/BatchSinglePartitionKeyTests.cs:560-577` expects 413 and `:582-594` expects 400 for 101 operations.

### Concept docs
`src/content/docs/05-replication-consistency.mdx` (line 249) covers batch atomicity, and `src/content/docs/16-session-tokens.mdx` (line 439) covers batch session handling. The docs are **silent** on batch operation-count and size limits and on who enforces them.

### Cross-SDK compatibility matrix
| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | No client limit (`int.MaxValue`); the server returns 400/413. | `Batch/SinglePartitionKeyServerBatchRequest.cs:23-24`; `Batch/BatchExecUtils.cs:76-136` |
| Java (ed606676) | Same as .NET: `super(Integer.MAX_VALUE, Integer.MAX_VALUE)`, and only checks `size() > 0`. `MAX_OPERATIONS=100` is used only by bulk. This **contradicts** the record's claim that Java validates op count client-side. | `implementation/batch/SinglePartitionKeyServerBatchRequest.java:23-24`; `BatchExecutor.java:54`; `BatchRequestResponseConstants.java:13-14`; `BulkExecutorUtil.java:52` |
| Python (cd74172) | No count or size validation; only the shape of each operation is checked. | `_cosmos_client_connection.py:2282-2308`; `container.py:1579-1626` |
| Go (fe7b7eb) | Rejects only an empty batch. | `cosmos_container.go:784-797` |
| Rust (ae748ad) | Documents "max 100 ops / 2 MB" but does not validate. Only the in-memory emulator enforces 100. | `azure_data_cosmos/src/clients/container_client.rs:1492-1520`; `azure_data_cosmos_driver/src/in_memory_emulator/operations.rs:4460-4461` |

### Bug assessment
**Not a bug, high confidence.** The behavior is uniform across all five SDKs. The request is sent once and the service returns a clear 400 or 413; no partial commit is possible because batches are atomic. Client-side enforcement would hard-code service limits that could change.

### Options
1. **(A) Keep server enforcement and document it** in the `TransactionalBatch` and `ExecuteAsync` XML remarks: "limits are enforced by the service; exceeding them returns 400/413". No behavior change.
2. **(B) Add client-side validation** (100 operations, 2 MB) that throws `ArgumentException` before sending. Fails fast, but diverges from all peers and risks drifting from the service limit.
3. **(C) Add an opt-in pre-validation** through an environment variable or option. Adds complexity for little gain.

### Recommendation
Choose **(A)**: it is consistent with every peer and keeps the service as the single source of truth. Close the gap with the record's proposed `BatchOverServiceOperationLimitIsSentToServerAsync` unit test, which uses a mock transport to assert that a 101-operation batch is serialized and sent exactly once and that the service's 400 surfaces unchanged. Also correct the record's Java note.

## GAP-016-a — Hub-region caching compiled out of the `INTERNAL` flavor

**Classification record:** behavior B-016, risk 2, suspected_product_bug false, status open.

**Question for the decision-maker:** Is excluding hub-region discovery/caching from `INTERNAL` builds a supported, permanent contract (document it), or must `INTERNAL` reach parity (and then get a test leg)?

### Current .NET behavior
No diff between pin 417ca338 and 04e7bfae for `Routing/`, `ClientRetryPolicy.cs`, or `templates/build-internal.yml`.

- The abstract `TryCacheHubRegionLocationForPartition` is declared only under `#if !INTERNAL` (`Microsoft.Azure.Cosmos/src/Routing/GlobalPartitionEndpointManager.cs:84-94`), as are its Core and NoOp overrides (`Routing/GlobalPartitionEndpointManagerCore.cs:332-384`, `Routing/GlobalPartitionEndpointManagerNoOp.cs:75-81`) and the success-path caller (`Handler/AbstractRetryHandler.cs:38-50`).
- The exclusion is wider than caching. In `ClientRetryPolicy`, `INTERNAL` also drops the hub flag fields (`ClientRetryPolicy.cs:49-51`, `:68-71`, `:96-98`), the hub-cache lookup/header attachment on dispatch (`:342-386`), and the "set header after 2× 404/1002" step (`:763-782`); and it lowers `MaxSessionTokenRetryCount` from 2 to 1 (`:28-32`). So `INTERNAL` keeps the legacy 404/1002 behavior with no hub discovery.
- Not everything is excluded: `IsHubRegionRoutingActive` and its uses in `TryMarkEndpointUnavailableForPartitionKeyRange`/PPCB eligibility are unguarded (`GlobalPartitionEndpointManagerCore.cs:177`, `:301`, `:721-729`), and `ReadConsistencyStrategy.LastCommittedSingleWriteRegion` still sets the hub header unconditionally (`Handler/RequestInvokerHandler.cs:572-577`). In `INTERNAL`, those reads can therefore drive 403/3 failover marking but never warm the success cache (inferred from guard placement).
- Deliberateness: PR #5648 (c465c98ca) states under "Feature Flag": "Preprocessor guard: `#if !INTERNAL` — internal builds retain the existing 2-retry behavior", with a runtime env-var kill switch as well (`Util/ConfigurationManager.cs:685`). The guards date back to #5447 (81f653f5d).
- `templates/build-internal.yml` only runs `DotNetCoreCLI@2 build` with `DefineConstants="... INTERNAL"`; no test task. The existing test is itself inside `#if !INTERNAL` (`tests/Microsoft.Azure.Cosmos.Tests/PartitionKeyRangeFailoverTests/GlobalPartitionEndpointManagerUnitTests.cs:510-617`).

### Concept docs
cosmosdb-design-docs @ 22484103 has no hub-region-processing-only header, 403/3 discovery, or PPAF hub cache content. Related background only: `src/content/docs/16-session-tokens.mdx` § 404/1002 semantics (l.172, l.191) and hub/satellite roles (l.673-675); `05-replication-consistency.mdx` l.426. The record's ref `09-global-distribution.mdx` § "Evidence limits and historical chapter" (l.65) is generic and says nothing about this. Docs are silent on build flavors.

### Cross-SDK compatibility matrix
| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | Default flavor: header after 2× 404/1002 + per-partition hub cache on success; `INTERNAL`: excluded | `GlobalPartitionEndpointManagerCore.cs:332-384`; `ClientRetryPolicy.cs:342-386`, `:763-782` |
| Java (ed606676) | Sends header after 2nd 404/1002 retry; 403/3 on reads forces PPAF per-partition override (`forceFailoverThroughReads`), persisted in the PPAF map. No separate success-time hub-confirm cache found (no "hub" match in the PPAF manager) | `implementation/ClientRetryPolicy.java:320-337`, `:108-118`, `:601-607`; `implementation/perPartitionAutomaticFailover/GlobalPartitionEndpointManagerForPerPartitionAutomaticFailover.java:183`, `:274-300` |
| Python (cd741724) | N/A — no hub-region header or caching (no matches for `hub` in `azure/cosmos`) | rg over `sdk/cosmos/azure-cosmos/azure` |
| Go (fe7b7eba) | N/A — absent (no matches for `hub` in `sdk/data/azcosmos`) | rg over `sdk/data/azcosmos` |
| Rust (ae748ad6) | Implemented: header latch, 403/3 → `AdvanceHubRegionDiscovery`, cache populated on success, PPAF single-master | `azure_data_cosmos_driver/src/driver/pipeline/retry_evaluation.rs:522-575`; `driver/pipeline/operation_pipeline.rs:1262`, `:1528-1530`; `CHANGELOG.md:230`, `:335` |

### Bug assessment
**Not a bug — high confidence** that the exclusion is deliberate (PR #5648 text + guard on the abstract member). Agrees with the record. Residual **test/CI gap**: the `INTERNAL` contract (including `MaxSessionTokenRetryCount=1`) is unpinned, and the partially-unguarded hub paths (`RequestInvokerHandler.cs:572-577`, Core `:177`) mean `INTERNAL` behavior for `LastCommittedSingleWriteRegion` is mixed rather than cleanly "legacy" — worth an owner look (medium confidence that it is benign).

### Options
1. **(A) Document the exclusion + add an `INTERNAL` test leg asserting legacy behavior** (one 404/1002 retry, no hub header from CRP, no cache write). Pros: freezes an intended contract; catches accidental drift. Cons: needs `dotnet test` with `INTERNAL` in `build-internal.yml` (CI cost).
2. **(B) Bring `INTERNAL` to parity** (remove guards, run hub tests under both flavors). Pros: one behavior, matches Rust/default .NET. Cons: changes retry/latency behavior for internal (compute/gateway) consumers; needs their sign-off.
3. **(C) Doc-only comment in `build-internal.yml`/source** stating the exclusion is intentional. Cheapest; leaves the mixed-path question untested.

### Recommendation
**(C) now, (A) when CI capacity allows.** The intent is explicit in PR #5648. Add a short source comment beside `GlobalPartitionEndpointManager.cs:84` citing #5648, and record it in the changelog/internal notes. If `INTERNAL` consumers rely on `LastCommittedSingleWriteRegion`, follow with (A)'s minimal `INTERNAL` unit test. Confirm with the PPAF owners and the internal-flavor consumer team (`[Owner]` of the hub tests) that the mixed paths are acceptable.

## G-DIRECT-008-2 — `ValidatesReadMultipleReplicaAsyncExcludesGoneReplicas` asserts the opposite of its name

**Classification record:** behavior B-DIRECT-008, risk 2, suspected_product_bug false, status partially-covered.

**Question for the decision-maker:** Should `StoreReader.ReadMultipleReplicaAsync` results contain 410 replicas when `requiresValidLsn: false` (current design), with the test renamed/re-messaged to match, or should Gone always be excluded?

### Current .NET behavior
At 04e7bfae the Direct code is in-repo at `Microsoft.Azure.Cosmos/Direct/src/Store/` (integrated by #6159, 011f21276); it also exists on `origin/direct/main` as `Microsoft.Azure.Cosmos/src/direct/StoreReader.cs`. Pin 417ca338 has identical test/source (no diff; the assertion is at the same line 152).

- The test (`Microsoft.Azure.Cosmos/tests/Microsoft.Azure.Cosmos.Tests/Direct/Store/QuorumReaderTests.cs:32-155`) exercises `StoreReader` directly, not `QuorumReader`. It calls `ReadMultipleReplicaAsync(..., requiresValidLsn: false, ..., forceReadAll: true)` (`:132-141`) with a mock that **returns** a 410 `StoreResponse` instead of throwing. Line 152 asserts `responses.Any(... == StatusCodes.Gone)` with message "410 Gone response should not be included."
- Why it passes: a `StoreResult` built from a `StoreResponse` is always `isValid: true` (`Direct/src/Store/StoreResult.cs:132`), and the collector adds any valid result (`Direct/src/Store/StoreReader.cs:339-347`).
- Production differs. The real transport converts 410 into exceptions (`Direct/src/Transport/TransportClient.cs:849-854`, `:916-996`), and 410/1002 becomes `PartitionKeyRangeGoneException` (`:944`), which `VerifyCanContinueOnException` rethrows and aborts the read (`StoreResult.cs:585-592`, called at `StoreReader.cs:334-337`). For other 410s, exception-based results are valid only if `!requiresValidLsn` (`StoreResult.cs:239-241`). So with `requiresValidLsn: true`, Gone is excluded and only sets `hasGoneException`, which drives refresh/throw (`StoreReader.cs:360-395`). With `false`, Gone **is** included by design.
- Every `QuorumReader` call uses `requiresValidLsn: true` (`Direct/src/Store/QuorumReader.cs:317-321`, `:648-652`, `:723-727`) except the GCLSN barrier phase (`:813-817`, `!hasConvergedOnLSN`). `ConsistencyReader.ReadAnyAsync` uses `false` (`Direct/src/Store/ConsistencyReader.cs:284-288`).

### Concept docs
`src/content/docs/05-replication-consistency.mdx` describes the quorum/LSN headers used by `QuorumReader` (l.603-606) and 404/1002 replica rejection (l.426). The record's anchor "Read path / ConsistencyReader internals" was not found by heading grep; the docs are silent on how 410 replica results are filtered in `ReadMultipleReplicaAsync`.

### Cross-SDK compatibility matrix
| SDK (commit) | Behavior | Evidence |
|---|---|---|
| .NET (04e7bfae) | Gone excluded iff `requiresValidLsn`; 410/1002 aborts; quorum paths use `true` | `StoreResult.cs:239-241`, `:585-592`; `QuorumReader.cs:317-321` |
| Java (ed606676) | Same algorithm: `isValid = !requiresValidLsn \|\| (status != GONE ... && lsn >= 0)`; Gone tracked via `hasGoneException`; quorum reads pass `true` | `implementation/directconnectivity/StoreReader.java:1046-1048`, `:313-332`, `:817`, `:1102`; `QuorumReader.java:392-393`, `:670-672`; `ConsistencyReader.java:268-273` |
| Python (cd741724) | N/A — gateway-only (`ConnectionMode` has only `Gateway`); no QuorumReader/StoreReader | `azure/cosmos/documents.py:210-215`; rg `QuorumReader\|StoreReader` → 0 hits |
| Go (fe7b7eba) | N/A — no direct/replica reader (rg `QuorumReader\|StoreReader\|rntbd` → 0 hits in `sdk/data/azcosmos`) | rg |
| Rust (ae748ad6) | N/A — no client-side replica quorum reader (rg `QuorumReader\|StoreReader\|read_multiple_replica` → 0 hits); RNTBD appears only in gateway-v2 transport | rg over `sdk/cosmos` (RNTBD framing appears only in the gateway-v2 transport) |

### Bug assessment
**Bug-adjacent (test-quality) — high confidence. No product bug.** Agrees with the record. Including Gone under `requiresValidLsn: false` is intentional and matches Java. The test name and message are wrong, and its mock is unrealistic: a non-throwing 410 `StoreResponse` does not occur through the real `TransportClient`, and 410/1002 would actually abort the read.

### Options
1. **(A) Fix the test to match the design:** rename to `...IncludesGoneReplicasWhenLsnNotRequired`, correct the message, and add a sibling case with `requiresValidLsn: true` using a thrown `GoneException` (non-1002) asserting exclusion. Pros: pins both branches; no product change. Cons: none material.
2. **(B) Change product to always exclude Gone.** Cons: diverges from Java; affects `ReadAnyAsync` and the GCLSN barrier phase; behavior risk with no customer driver.
3. **(C) Only flip the message text.** Cheapest; leaves the `requiresValidLsn: true` path and the unrealistic mock unaddressed.

### Recommendation
**(A).** It closes the gap without product risk and matches Java. Use a mocked `TransportClient` that throws `GoneException` (and a separate `PartitionKeyRangeGoneException` case asserting the read throws). The record's proposed_test ("assert message and expectation agree") is satisfied by the rename and extended by the `requiresValidLsn: true` case. The `cosmosdbcomputeteam` owner should confirm the rename.

