---
name: simplify-diff
description: Refinement pass after build and review, before handoff. Simplify the whole branch diff against its merge base, respect design boundaries, and report production and test churn separately. Use when I ask to simplify, trim, dedup or de-overengineer a branch or PR. Distinct from the built-in /simplify, which reviews only the current changes.
---

# Simplify diff

Review the whole diff from the merge base (the PR's base branch, else the default branch), including in-scope untracked files. If the base is unclear, ask. **Knowing what works now, what would you omit?**

- **KISS / YAGNI:** Cut dead code, abandoned attempts, debug scaffolding and speculative abstractions.
- **High cohesion, low coupling:** Enforce invariants at their owner. Remove leaky abstractions and unnecessary shared state. Trace workarounds and swallowed errors to their root cause.

Before applying a cut:

1. **Behaviour preservation:** Can every existing consumer still make the same calls and observe the same results? Never delete a required public symbol, even with zero local callers.
2. **DRY:** Before reusing code, ask whether the rules must change together. If not, reject reuse. Identical code implementing independent policies must stay separate.

Keep tests intact. Handle behaviour changes as fixes, not refactors. Check **Owner / Reuse / Not added** against any approved design. Fix deviations or list them in the exit report for me to rule on.

Rerun the affected checks. Report `git diff --numstat <base>` plus untracked additions: `Production +18/-6 · Tests +74/-0`. Separate generated files. Explain disproportionate churn. No LOC targets.

Next step after this: the `harden-tests` skill, and `/security-review` if the change touches untrusted input.
