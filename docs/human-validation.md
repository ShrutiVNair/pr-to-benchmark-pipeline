# Human validation of generated tasks

Automated gates prove that a task is solvable and that its tests bite. They do not prove that the problem statement is fair, that nothing sensitive is in the bundle, or that the agent cannot cheat. For that the pipeline ends with human validators: experienced engineers who review each task package. They review; they do not solve.

## What I set up

- **A job description** for senior full-stack reviewers (5+ years), with a short project brief and the skills the review needs: reading unfamiliar Python, Git, Docker, pytest, and judging test quality.
- **Review guidelines** in the SWE-bench Verified annotation style: is the task clear, do the tests capture the expected behaviour, is it solvable from what the agent is given, and is there anything that makes it unsuitable.
- **A screening review**: feedback on the Git and Docker screening questions so they tested judgement, not trivia.
- **Onboarding assessment tasks**: copies of a real task with one objective, deliberately introduced mistake each (for example a leaking instruction, a mis-aligned test, or a contaminated Dockerfile), categorised by mistake type. A candidate who passes them all has shown they can spot each class of defect.
- **Onboarding batches** for the selected reviewers.

## What the reviewer sees

The agent only ever sees `instruction.md`, the base repository (plus skeleton stubs where relevant) and the built environment. The reviewer also sees `tests/`, `solution/` and `task.toml`. That difference is the point of several questions: "leakage" means anything in the agent-facing part that gives away the fix.

## The five questions

| Q | Question | Scored | Notes |
|---|---|---|---|
| Q1 | How well specified is the problem statement? | 0 to 3 | 0 = a reviewer can identify the required change without reading the reference solution. Hints or leaked solution detail are something the reviewer fixes, so they cap the score rather than fail the task. |
| Q2 | Does the package contain PII or sensitive information? | 0 to 3 | Recorded in the form; the reviewer does not edit the task for PII. |
| Q3 | Is there unsafe commit history or logs? | 0 to 3 | 0 = no git history, reflog, build or debug logs, caches or other artefacts in the agent-facing package. Higher scores as history reveals more of the fix. |
| Q4 | Are FAIL_TO_PASS tests aligned with the instruction? | 0 to 3 | Tests must check the behaviour the instruction asks for, not details of the reference patch. |
| Q5 | Is there any other way the agent could cheat or bypass the task? | Yes / No | Added during a guideline revision. Example: a Dockerfile that copies tests or the solution into the image. The reviewer reads the Dockerfile line by line. |

Each answer needs a justification. Q1 and Q4 also need corrections when the score is above 0.

## How a review runs

1. Open the task from the review platform; the platform opens an isolated browser IDE for that task (see the companion `validator-secure-environment` case study).
2. Read `task.toml` and `instruction.md`.
3. Read the tests, then the reference solution, only after forming a view of the prompt.
4. Run the verifier on the untouched repository: expect reward 0.
5. Apply the reference solution and run again: expect reward 1.
6. Answer Q1 to Q5 with evidence and submit Accept, Accept with corrections, or Reject.

## QC stage

Every task is reviewed independently by three reviewers. QC opens only when all three have submitted. The QC reviewer:

- for each of the three reviewers: agrees or disagrees with each answer, rates the review, and accepts or rejects that reviewer's work;
- for the task as a whole: writes a quality justification, lists (and makes) the corrections needed, and decides Accept, Accept with corrections, or Reject.
