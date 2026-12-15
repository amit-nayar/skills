---
name: feature
description: Playbook for building a feature or non-trivial fix end to end: orient, design (gated on my agreement), plan, build, verify, review, simplify, harden, hand off. Use when I ask to work on, implement or build a feature, Linear issue or non-trivial change, or say "feature playbook".
---

# Feature playbook

Follow every step in order. Don't skip one silently. If a step doesn't apply, say so in one line and move on. Steps that name a skill mean invoke that skill with the Skill tool, not paraphrase it.

## 1. Orient

- Read the Linear issue and its comments, if there is one. Read linked PRs, Slack threads and docs.
- Read the code the change touches, its callers and the nearest `AGENTS.md`/`CLAUDE.md`.
- Find existing helpers and patterns to reuse before proposing new code.

## 2. Design (gate)

Propose the approach in a short message:

- **Problem and resulting behaviour**, in a few sentences.
- **Owner:** where each new invariant or rule lives.
- **Reuse:** which existing code you build on.
- **Not added:** what you deliberately leave out.
- Open questions, each with your recommended answer.

**Stop and wait until I agree.** Iterate on my feedback. Don't plan or write code before I say the design is right. If I say "grill me", use the `grill-me` skill.

## 3. Plan

Write a step-by-step plan: files, order, tests, how you'll verify. Then do a second pass. Reread the code each step touches, and fix what the first pass missed. Show me the plan only if it changed the design.

## 4. Build

Follow the plan. Write tests with the code. If reality contradicts the design, stop and tell me instead of improvising a different design.

## 5. Verify

Run the repo's lint, type checks and the targeted tests. For Android SDK or viewer changes, use the `verify-android-change` skill. Show evidence, not intent.

## 6. Review

Run `/code-review` on the change. Fix confirmed findings.

## 7. Simplify

Use the `simplify-diff` skill. Check its cuts against the Owner / Reuse / Not added from step 2.

## 8. Harden

- Use the `harden-tests` skill.
- If the change touches input parsing, file handling, auth, network or native code, run `/security-review`.

## 9. Hand off

Report: what changed and why, the evidence from step 5, the churn line from step 7, and what wasn't verified. Don't commit, push or open a PR unless I ask.
