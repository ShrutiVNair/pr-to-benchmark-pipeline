# Static and execution checks for a task package

A generalised reference for the checks a reviewer runs when they receive a Harbor-format task package, and again after every fix. They answer one question: is this package safe, consistent and correctly graded?

## Files a package must have

| Path | Required | Notes |
|---|---|---|
| `instruction.md` | Yes | Agent-facing; no solution hints |
| `task.toml` | Yes | Metadata and timeouts complete |
| `environment/Dockerfile` | Yes | Builds the agent image only |
| `solution/solve.sh` | Yes | Oracle launcher |
| `solution/solution.patch` | Yes | Reference patch |
| `tests/test.sh` | Yes | Writes the reward |
| `tests/` selector lists | Yes | Non-empty FAIL_TO_PASS; PASS_TO_PASS regression set |
| Skeleton guide | Only for skeleton tasks | Must not contain the solution |

## Check catalogue

| ID | Check | Fails when | Fix, then |
|---|---|---|---|
| C1 | Metadata completeness | Task id, category, language and runtime, base commit, difficulty / solution / verification explanations, expert time estimate or timeouts are empty or placeholder | Fill with accurate text |
| C2 | Instruction to verifier contract | Instruction is empty or title-only; concrete values contradict the assertions; it describes a different problem; it contains hints or the diff | Make prompt and tests describe the same contract; re-run no-op and oracle |
| C3 | Agent image cleanliness | The Dockerfile or its COPY sources bring in `tests/`, `solution/`, or QA copies of the reference patch | Agent image = base repo + runtime dependencies only |
| C4 | Reward contract | `tests/test.sh` does not create the log dir and write `/logs/verifier/reward.txt` with 0 / 1 | Restore reward writing; confirm both runs produce the file |
| C5 | Selectors | FAIL_TO_PASS empty; selectors not actually run; base already passes FAIL_TO_PASS; oracle fails FAIL_TO_PASS | Fix selectors or patches; re-measure |
| C6 | Dependency pinning | Verify-time `apt-get`, `pip install` or piping `curl` into a shell makes grading flaky, or key dependencies float | Bake dependencies into the image; pin |
| C7 | Secrets and PII | Tokens, private keys, webhooks, DSNs with passwords, real corporate emails, internal hosts, or base64 that decodes to any of these, anywhere in the bundle | Redact; re-scan the whole tree |
| C8 | Solution leakage outside `solution/` | The fix is recoverable from CI artefacts, coverage output, old trial folders, logs, environment copies or git history | Delete; keep the reference fix only under `solution/` |
| C9 | Timeout consistency | The instruction's time limit disagrees with the agent timeout, or the verifier timeout is too short for the suite | Align; re-run oracle |
| C10 | No-op and oracle execution | No-op is not 0 or oracle is not 1 | Mandatory after every material edit; reading is not enough |

## Commands

```bash
# tree
find . -maxdepth 3 -type f | sort

# secret and leak heuristics
rg -n 'BEGIN (RSA|OPENSSH) PRIVATE KEY|sk_live|sk_test|Bearer |hooks\.slack\.com' .
rg -n 'COPY|ADD' environment/Dockerfile

# metadata presence
rg -n 'difficulty_explanation|solution_explanation|verification_explanation|expert_time_estimate' task.toml

# execution
harbor run --path . --agent nop      # expect 0
harbor run --path . --agent oracle   # expect 1
```

## Mapping to the reviewer rubric

| Check | Rubric question |
|---|---|
| C2 | Q1 instruction quality |
| C7 | Q2 PII / sensitive data |
| C8 | Q3 unsafe history or logs |
| C4, C5, C10 | Q4 FAIL_TO_PASS alignment |
| C3 | Q5 cheat / bypass |
| C1, C6, C9 | Blockers |
