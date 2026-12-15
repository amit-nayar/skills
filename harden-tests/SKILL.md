---
name: harden-tests
description: Check that the tests on a branch actually test the right things. Each new or changed test must fail without the change, assert behaviour rather than implementation, and cover the edge cases the change introduces. Use after simplify-diff, or when I ask to harden, audit or strengthen tests on a branch or PR.
---

# Harden tests

Review the tests in the whole diff from the merge base (the PR's base branch, else the default branch). If the base is unclear, ask. **Would these tests catch the bug if the change were reverted or broken?**

For each new or changed test:

1. **Fails without the change:** Revert or break the production change locally and run the test. It must fail. If it passes, it tests nothing. Restore the change afterwards.
2. **Behaviour, not implementation:** Assert what a consumer observes. Avoid asserting private calls, call counts or internal state unless that is the contract.
3. **No false confidence:** No assertions that can't fail, no swallowed exceptions, no sleeps standing in for synchronisation, no mocks of the code under test.

Then look for gaps in what the change introduces:

- Boundaries: empty, null, zero, one, max, off-by-one.
- Error paths: invalid input, failed calls, cancellation, timeouts.
- State: repeated calls, ordering, concurrency, lifecycle (Android: rotation, process death).
- Each bug fix has a regression test that reproduced the bug first.

Add or fix tests for real gaps only. Don't pad coverage, and don't test the framework. Don't change production code here. If a test exposes a bug, report it instead of fixing it.

Run the affected tests only, not the full suite. Report each test checked (fails without the change: yes or no), the gaps you filled, and gaps you left with the reason.
