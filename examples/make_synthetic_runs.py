#!/usr/bin/env python3
"""Write a small SYNTHETIC set of Harbor-style run folders for trying build_report.py.

Nothing here comes from a real benchmark: task names, tests and rewards are made up.

    python examples/make_synthetic_runs.py --out examples/synthetic
    python tools/build_report.py --runs examples/synthetic/runs --agent demo-agent \
        --tasks examples/synthetic/tasks --out report.html --md summary.md
"""
import argparse
import json
from pathlib import Path

# name, skeleton_required, F2P tests, P2P tests, agent outcomes per trial
# outcome: "pass" | "none" (no F2P fixed) | "partial" | "regress" | "patch"
TASKS = [
    ("demo-sdk-001", False, ["tests/test_cfg.py::test_default"], ["tests/test_cfg.py::test_load"],
     ["pass", "pass", "pass", "pass", "pass"]),
    ("demo-sdk-002", False, ["tests/test_io.py::test_retry", "tests/test_io.py::test_timeout"],
     ["tests/test_io.py::test_read"], ["partial", "pass", "none", "partial", "regress"]),
    ("demo-sdk-003", True, ["tests/test_store.py::test_query", "tests/test_store.py::test_limit"],
     ["tests/test_util.py::test_slug"], ["none", "patch", "none", "partial", "none"]),
    ("demo-sdk-004", True, ["tests/test_events.py::test_last_event"], ["tests/test_events.py::test_init"],
     ["none", "pass", "none", "none", "none"]),
]


def verifier_log(failing, graded_total, patch_error=False):
    out = []
    if patch_error:
        out += ["error: patch failed: tests/test_store.py:40", "error: tests/test_store.py: patch does not apply"]
    out.append("============================= test session starts ==============================")
    n_fail = len(failing)
    out.append(f"========== {n_fail} failed, {graded_total - n_fail} passed in 1.23s ==========")
    if failing:
        out.append(f"GRADED SELECTORS NOT PASSED ({n_fail}/{graded_total})")
        out += failing
    return "\n".join(out) + "\n"


def write_trial(root: Path, task: str, trial: int, reward: float, log: str):
    d = root / f"{task}__t{trial}"
    (d / "verifier").mkdir(parents=True, exist_ok=True)
    (d / "verifier" / "test-stdout.txt").write_text(log)
    (d / "result.json").write_text(json.dumps({
        "task_name": task,
        "trial_name": f"{task}__t{trial}",
        "verifier_result": {"rewards": {"reward": reward}},
        "agent_execution": {"started_at": "2026-06-10T10:00:00Z", "finished_at": "2026-06-10T10:07:30Z"},
    }, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("examples/synthetic"))
    out = ap.parse_args().out
    runs, tasks_dir = out / "runs", out / "tasks"
    for name, skel, f2p, p2p, outcomes in TASKS:
        total = len(f2p) + len(p2p)
        (tasks_dir / name).mkdir(parents=True, exist_ok=True)
        (tasks_dir / name / "task.toml").write_text(
            f'version = "1.0"\n\n[metadata]\ntask_id = "{name}"\nskeleton_required = {str(skel).lower()}\n')
        write_trial(runs / "oracle", name, 0, 1.0, verifier_log([], total))
        write_trial(runs / "nop", name, 0, 0.0, verifier_log(f2p, total))
        for i, o in enumerate(outcomes):
            failing = {"pass": [], "none": f2p, "partial": f2p[:1], "regress": p2p, "patch": f2p}[o]
            write_trial(runs / "demo-agent", name, i, 1.0 if o == "pass" else 0.0,
                        verifier_log(failing, total, patch_error=(o == "patch")))
    print(f"synthetic runs written to {out}")


if __name__ == "__main__":
    main()
