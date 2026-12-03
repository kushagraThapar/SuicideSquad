---
name: merge-risk
description: Assess advisory automated-merge risk from a PR Review Router snapshot and candidate-bound evidence; recommend AI-only eligibility or human review without approving or merging.
---

# Merge-risk 0.1.0

Use the supplied versioned SuicideSquad package checkout, not a personal install.
Read `docs/pr-review/README.md` and `docs/pr-review/review.schema.json`.

1. Require a coherent snapshot and explicit independent review results. Collect
   actual evidence; never fill unknown fields with successful defaults.
2. Run `python3 <package>/tools/pr-review/evaluate.py --input <review.json>`.
   It validates input and reuses changed-file -> component -> behavior/test/gap
   lookup plus risk rules. Non-.NET targets are explicitly unmapped/high risk
   until they have an adapter. Report map pin/drift and all fired rules.
3. Interpret `merge_risk.recommendation`:
   - `ai_only_eligible`: conditional advisory recommendation only, requiring
     low mapped risk, complete context, all three independent affirmative
     judgments, no required finding/gap, six-SDK dispositions, current exact
     candidate unit and service/challenge proof, and verified governance/scope.
   - `human_review_required`: list every blocker or missing proof. Unknown,
     stale, skipped, malformed, draft/closed, conflicted or protected-surface
     changes cannot qualify. Do not describe this as a proven code defect.
4. Preserve unresolved findings and earlier failures through re-review. Re-fetch
   the snapshot if base/head changes and invalidate affected proof. An actual
   queue/merge candidate is not the head SHA unless independently established.

`authorization` is always `none`. Do not approve, merge, post, label, enable
auto-merge, alter policy/protections or execute untrusted code. Supplied receipts
are assertions whose authenticity this prototype cannot attest. Neither the
positive test fixture nor a local low-risk recommendation qualifies a scope or
activates D-06/D-11. Existing repository/org/CODEOWNERS requirements still apply.
