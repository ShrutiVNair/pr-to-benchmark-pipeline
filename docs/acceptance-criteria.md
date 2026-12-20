# Task acceptance criteria

A generalised version of the acceptance criteria I wrote for tasks that external reviewers verify and improve before they enter a benchmark. Programme-specific items (platform names, time-tracking rules, payment terms, internal model names) are removed.

A task is **accepted** only when it clears every gate below and a human QC reviewer accepts it. Submitting it, or passing one automated check, is not acceptance.

## Gate A: package sanity (before spending any model budget)

Run the checks in this order after every material change:

**No-op -> Oracle -> Instruction check -> Test check -> End-to-end check**, then **Run -> Analyse**.

| Check | Required result |
|---|---|
| No-op | The unsolved repository fails: reward 0 |
| Oracle | The reference solution passes: reward 1 |
| Instruction check | All criteria pass on the latest `instruction.md` |
| Test check | All criteria pass on the latest FAIL_TO_PASS / PASS_TO_PASS set |
| End-to-end check | Passes |

Only "Run before Analyse" is strictly required, but this order catches broken packages before model trials are spent on them. Do not run model trials on a package that fails Gate A.

## Gate B: difficulty band

On a 5-trial model run:

| Result | Meaning | Outcome |
|---|---|---|
| 3 or 4 of 5 trials fail | Hard enough, still solvable | Eligible |
| 0 to 2 of 5 trials fail | Too easy | Rejected for difficulty; harden and re-run |
| 5 of 5 trials fail | Too hard or broken | Rejected until the instruction, tests or environment are fixed |

Trial budgets per task are capped, and only model runs consume them. Static checks and analysis do not.

## Gate C: solvability

- Oracle = 1 proves the task can be solved with the reference change.
- No-op = 0 proves the verifier is not trivially satisfied.
- 5/5 model failures is treated as "possibly broken" until someone shows otherwise.

## Gate D: alignment

| Item | Requirement |
|---|---|
| Behavioural base | `solution/solution.patch` defines the intended change |
| Instruction | Describes that behaviour fully without leaking the patch |
| FAIL_TO_PASS | Matches the instruction; fails before the fix, passes after |
| PASS_TO_PASS | Passes before and after the fix |

A task that passes the harness but has drift between prompt, tests and solution is not ready.

## Rubric (reviewer form)

Each submission answers five questions with a score, a written justification, and corrections where required.

| Q | Topic | Target | What the reviewer may edit |
|---|---|---|---|
| Q1 | Instruction quality | 0 (clear); if not, supply a corrected statement and fix `instruction.md` | Instruction |
| Q2 | PII / sensitive data | 0, or clearly synthetic | Form only; record the redaction needed |
| Q3 | Unsafe history or logs | 0 | Form only |
| Q4 | FAIL_TO_PASS alignment | 0; if not, fix the tests and note the fix | Tests |
| Q5 | Cheat / bypass path | No; if yes, fix the Dockerfile and re-verify | Dockerfile |

Reject-level answers (severe PII, recoverable solution in history, unresolved bypass) block acceptance.

## Allowed edits

Reviewers may change only `instruction.md`, the FAIL_TO_PASS tests and `environment/Dockerfile`. Everything else is read-only in the review environment. This keeps the reference solution fixed and makes every change reviewable.

## Summary card

A task is accepted only if all of these hold:

1. The review session was run under the programme's monitoring rules.
2. Q1 to Q5 are complete with justifications and required corrections.
3. Solution, instruction and FAIL_TO_PASS are aligned.
4. No-op = 0, Oracle = 1, instruction, test and end-to-end checks green on the latest state.
5. The model run is in the band (3 or 4 of 5 fail) and has been analysed.
6. The submission gate is green and human QC accepts.
