# __APP__: test plan

<!-- Written by the agent in Phase 3, sent to the owner for review. Update after every review round. -->

<N> Compose UI tests in `__MODULE__/src/androidTest/java/<package path>/`. Written before the
implementation. First run against stub screens: **<x> fail, <y> pass**. All failures are
`AssertionError` (missing node or wrong value): no compile errors, no crashes.

Passing on stubs (expected): <generic contract checks with nothing to check yet, "must not exist" checks>.

## Behaviour tests → acceptance checks (UX_SPEC §7)

| Class | Test | §7 |
|---|---|---|
| <Screen>Test | <subject_condition_expectedResult> ("<expected text>") | 1 |

## Contract tests (one class per screen, 7 checks each)

dark / light / max font (+ screenshots), accessible labels, touch target ≥ __MIN_TOUCH__ dp,
rotary/D-pad reachability, required tags from §6.

## Review

- [ ] Owner reviewed the list above
- [ ] Changes requested: <…>
- [ ] Approved and locked: `python .github/skills/figma-compose-tdd/scripts/test-lock.py lock --module __MODULE__ --approved-by "<owner>"`
