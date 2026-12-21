# From merged PRs to graded agent tasks

An AI-assisted pipeline that turns reviewed, merged pull requests from a private Python codebase into standalone, container-graded coding tasks for evaluating AI agents, with an "interface skeleton" for PRs that add new public APIs and a human validation stage at the end.

> **Case study.** The pipeline source code and the generated tasks are proprietary to my employer and its client and are not included. This repository contains the write-up, generalised method documents, and a small report builder (rewritten to be generic) that runs on synthetic data.

## Context

Built in June 2026 at Deccan AI, a data-services company that produces evaluation and training data for AI labs. The source was a private Python SDK repository belonging to a client. Output format: [Harbor](https://github.com/laude-institute/harbor) tasks in the DeepSWE layout.

## Problem

We needed an objective benchmark of real software-engineering work on a private codebase: given only a problem description and the repository, can an agent produce a change that passes the same tests a human reviewer used to merge the original fix?

A merged PR already has the two hard parts: the correct change (the answer key, never shown to the agent) and tests that prove it works (reused, unedited, as the hidden grader). The work is packaging it so that:

- the agent sees the problem, never the answer;
- the PR's own tests grade the result (fail before the fix, pass after);
- every task builds and runs reproducibly in a container;
- tasks that add **new** public APIs can still be graded fairly.

## What I built / my role

**AI-assisted design and build.** The pipeline was designed and implemented in Cursor at my direction. My part:

- Wrote the specification prompt: eleven stages from PR ingestion to reporting, with the rule that the pipeline is designed (architecture, schemas, decision logic, verification) before any code is written.
- Set the rule that task type is metadata only, and that a skeleton is decided by whether the hidden tests can grade every valid solution.
- Pushed for problem statements in plain English that pass a quality rubric (not vague, no leakage) before a task ships.
- Worked through the skeleton design questions: in the prompt or on disk, overlaid or baked in, and whether an agent-facing guide file helps or over-specifies. See [docs/interface-skeleton.md](docs/interface-skeleton.md).
- Wrote the acceptance criteria and the static-check reference for reviewers ([docs/acceptance-criteria.md](docs/acceptance-criteria.md), [docs/static-checks.md](docs/static-checks.md)).

**Led the human validation stage.** Wrote the job description for senior reviewers, the review guidelines and rubric, onboarding assessment tasks with deliberately introduced mistakes, and ran the onboarding batches. See [docs/human-validation.md](docs/human-validation.md).

## Architecture

```mermaid
flowchart TD
    A["PR mining<br/>audit repos for runnability,<br/>keep PRs whose tests fail before / pass after"] --> B["PR analysis<br/>base + merge commit, changed source vs test files,<br/>new files, public APIs added / modified"]
    B --> C["Classification (metadata only)<br/>bug fix / feature / API extension ..."]
    B --> D{"Interface stable?<br/>can hidden tests grade<br/>every valid solution?"}
    D -- "yes: existing API" --> E["No skeleton"]
    D -- "no: new public surface" --> F["Interface skeleton<br/>signatures + one-line intent docstring + bare return,<br/>baked into the base repo"]
    E --> G["Problem statement<br/>rubric-gated, leak-scrubbed"]
    F --> G
    G --> H["Harbor task<br/>instruction.md, task.toml, environment/,<br/>tests/test.patch + test.sh, solution/"]
    H --> I{"Gates<br/>oracle = 1, no-op = 0"}
    I -- "fail" --> B
    I -- "pass" --> J["Agent evaluation<br/>5 trials per task, pass@5"]
    J --> K["Report<br/>gates, pass@k, failure modes"]
    K --> L["Human validators<br/>3 independent reviews + QC"]
```

Key design points:

- **Tests are reused, not written.** FAIL_TO_PASS and PASS_TO_PASS selectors come from the merge commit unedited. The test files ship as `tests/test.patch` and are applied only at grading time, so the agent cannot read the assertions. The verifier runs the whole test tree (to keep the upstream import order) but scores only the graded selectors.
- **Self-contained tasks.** The repository is vendored at the base commit into the task, so tasks build without access to the private source repo. Images are pinned to `linux/amd64`.
- **Reference patch computed against the starting state.** For skeleton tasks the reference patch is the diff from (base + skeleton) to merge, so it applies cleanly in the built image.
- **Two gates before any model runs.** Oracle (apply the reference patch, reward must be 1) proves the task is solvable and aligned. No-op (change nothing, reward must be 0) proves the tests really gate the change and that the skeleton leaks nothing.

The task layout:

```
<task-id>/
├── task.toml            # metadata + verifier / agent / environment budgets
├── instruction.md       # the problem statement the agent sees
├── environment/
│   ├── Dockerfile       # unpack vendored repo, git init, install deps
│   └── repo_base.tar.gz # repo at base commit (+ skeleton stubs if any)
├── tests/
│   ├── test.sh          # applies test.patch, runs tests, writes reward
│   └── test.patch       # test files from the merge commit
└── solution/
    ├── solve.sh         # used by the oracle agent
    └── solution.patch   # reference change, never in the image
```

## Stack

Python, Git (diff and AST analysis of PRs), Docker, Harbor (oracle and no-op agents, pass@k runs), mini-swe-agent with an OpenAI model for the agent evaluation, pytest. Built with Cursor.

## Results

From the internal analysis document for the batch (June 2026):

| | Value |
|---|---|
| Merged PRs converted | 20 -> 20 tasks |
| With skeleton (new public interface) | 9 |
| Without skeleton (existing code) | 11 |
| Oracle gate (reward 1.0) | 20/20 |
| No-op gate (reward 0.0) | 20/20 |
| Agent evaluation (mini-swe-agent + gpt-4.1, 5 trials each) | 100 clean trials, 0 errors |
| Solved at pass@5 | **8/20** |
| Skeleton tasks solved | 2/9 (mean reward 0.044) |
| Non-skeleton tasks solved | 6/11 (mean reward 0.327) |

How to read it: 8/20 is a useful spread, with some tasks solved on every attempt, some occasionally and some never. Because every task passed the oracle gate, the unsolved ones are unsolved because the agent did not find the fix, not because the task is broken. Skeleton tasks were harder, as expected: the skeleton removes guessing about names, not the design work of implementing several new symbols.

## What I learned

- **Gates are the cheapest evidence of task quality.** Oracle = 1 and no-op = 0 together answer "is it solvable?" and "does it leak?" before any model budget is spent. They are worth more than reading the task.
- **Fairness and difficulty are different knobs.** The skeleton made new-interface tasks gradable without making them easy (2/9 solved). The decision rule should be "can the tests grade every valid solution?", not "is this a feature?".
- **Patch-derived artefacts inherit the patch's scope.** The agent-facing skeleton guide listed everything the PR touched, which in one task was a whole existing class while the instruction asked for two methods. A reviewer caught it. The guide is better as a human audit file.
- **Harness details show up as agent failures.** Some failed attempts were the agent appending its own test to an existing test file, which stopped the held-out test patch from applying. Resetting test files before grading would separate those from real misses.
- **Problem statements need their own source.** Statements reconstructed from commit messages and diffs were enough to build and validate the pipeline, but tasks for external use should start from the original issue or PR description.

## Repo layout

```
.
├── README.md
├── docs/
│   ├── interface-skeleton.md    # the skeleton decision, design and trade-offs
│   ├── acceptance-criteria.md   # gates a task must clear to be accepted
│   ├── static-checks.md         # check catalogue for reviewing a task package
│   └── human-validation.md      # reviewer hiring, rubric, QC stage
├── tools/
│   └── build_report.py          # gate + pass@k + failure-mode report for Harbor runs
└── examples/
    └── make_synthetic_runs.py   # writes SYNTHETIC run folders to try the report on
```

## How to run the report builder

Python 3.9+, standard library only.

```bash
python examples/make_synthetic_runs.py --out examples/synthetic
python tools/build_report.py \
    --runs examples/synthetic/runs --agent demo-agent \
    --tasks examples/synthetic/tasks \
    --out report.html --md summary.md
```

On real Harbor output, point `--runs` at a folder holding `oracle/`, `nop/` and your agent's run folder. The verifier is expected to print a `GRADED SELECTORS NOT PASSED (n/m)` block followed by the failing selectors; adjust `parse_verifier` if yours differs.

---

By [Shruti Vinod Nair](https://github.com/ShrutiVNair) · Portfolio: [shrutivnair.vercel.app](https://shrutivnair.vercel.app) · [LinkedIn](https://www.linkedin.com/in/shrutivnair/)
