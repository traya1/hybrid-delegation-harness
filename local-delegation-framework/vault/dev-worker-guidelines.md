# Development Workflow

**Goal:** move quickly at first, then make the solution safe to keep, easy to understand, and ready to grow in the ways that actually matter.

## Related Notes

* [[vault/README]] explains how reusable guidance fits into the project knowledge base.
* [`orchestration/prompts/dev.md`](../../orchestration/prompts/dev.md) applies this workflow in the developer prompt.

## Phase 1: Prove it

Make the feature work.

This phase is allowed to be rough. The goal is to prove the behavior, validate the approach, and reduce uncertainty. Temporary comments, verbose naming, and imperfect structure are acceptable here.

### Rules for this phase 1

* Prioritize working behavior over elegance.
* Use clear temporary code over clever code.
* Do not confuse “working” with “done.”
* Keep the mess contained; do not let exploratory shortcuts spread across the codebase.

## Phase 2: Protect it

Lock the behavior down with tests.

Once the feature works, protect the intended behavior before making deeper changes. Tests should validate business logic and expected outcomes, not just specific implementation details.

### Rules for this phase 2

* Add or update tests before major cleanup.
* Treat tests as the contract for expected behavior.
* Refactoring is not complete unless behavior remains protected.

## Phase 3: Stabilize it

Refactor for readability and sound design.

Now that behavior is protected, make the code understandable and maintainable. This is where temporary naming, excessive comments, confusing structure, and weak boundaries should be cleaned up.

### Rules for this phase 3

* Rename things so intent is obvious.
* Prefer self-explanatory code over explanatory comments.
* Use comments mainly for why, constraints, or tradeoffs.
* Improve boundaries, reduce coupling, and remove misleading abstractions.
* The code should make sense to another developer without live narration.

## Phase 4: Harden it

Address the risks that actually matter.

Only after the code is understandable and behavior is protected should the team invest in deeper hardening work. “Scale” is too broad to be a useful instruction by itself, so this phase should be driven by the actual risk.

Examples:

* If the risk is maintainability, improve architecture and modularity.
* If the risk is team handoff, improve naming, API clarity, and documentation.
* If the risk is performance, measure first and optimize second.
* If the risk is reliability, improve error handling, observability, and recovery paths.

### Rules for this phase 4

* Do not optimize based on guesswork.
* Do not add complexity for hypothetical future needs.
* Harden the code in response to real usage, real risks, or clear near-term expectations.

---

## Team Standard

Code should not be considered complete at the “ugly but working” stage.

A feature is ready to share, review, merge, or hand off when:

* the behavior works,
* the behavior is protected by tests,
* the code is readable,
* the design is not misleading,
* and any deeper hardening is based on actual risk rather than vague future-proofing.

---

## What this workflow is trying to prevent

This workflow is meant to prevent a few common failures:

* treating prototype code as finished code,
* using tests as an excuse to keep poor structure,
* optimizing before the code is understandable,
* building for every possible future instead of the likely one,
* and handing teammates code that only makes sense with verbal explanation.

---
