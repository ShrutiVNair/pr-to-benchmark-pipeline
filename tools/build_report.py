#!/usr/bin/env python3
"""Build a gate + pass@k report for a batch of Harbor-format coding tasks.

Generalised from the report builder I used to review a batch of tasks generated
from merged pull requests. It reads Harbor run folders (oracle, nop and one
agent), works out per task whether the validation gates passed, how often the
agent solved it, and why failing attempts failed, then writes a Markdown
summary and a single self-contained HTML page.

Expected layout (one folder per agent, Harbor's default trial layout inside):

    RUNS/
      oracle/   .../<task>__<trial>/result.json
                .../<task>__<trial>/verifier/test-stdout.txt
      nop/      ...
      <agent>/  ...

Optional TASKS folder: one sub-folder per task with a task.toml. If the toml has
`skeleton_required = true` the task is counted in the skeleton split.

The verifier is assumed to print a block like

    GRADED SELECTORS NOT PASSED (2/7)
    tests/test_x.py::test_a
    tests/test_x.py::test_b

when any graded test fails. On the nop run, that list is the FAIL_TO_PASS set.

Usage:
    python tools/build_report.py --runs RUNS --agent my-agent \
        [--tasks TASKS] [--out report.html] [--md summary.md]
"""
from __future__ import annotations

import argparse
import glob
import html
import json
import os
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

esc = html.escape

FAIL_DEFS = {
    "patch_conflict": (
        "Graded test patch could not be applied",
        "The held-out test patch did not apply, so the graded tests never ran. In practice this happens when "
        "the agent edits an existing test file (for example by appending its own check), which shifts the lines "
        "the held-out patch expects. A harness that resets test files before applying the patch avoids this.",
    ),
    "no_impl": (
        "Required behaviour not implemented",
        "Every FAIL_TO_PASS test still failed after the agent's change.",
    ),
    "partial": (
        "Only part of the behaviour implemented",
        "Some FAIL_TO_PASS tests passed and others still failed.",
    ),
    "regression": (
        "Existing behaviour broken",
        "One or more PASS_TO_PASS tests failed. They pass before and after the reference fix, so the agent "
        "broke something that already worked.",
    ),
    "unknown": (
        "Other",
        "No graded selector failure could be parsed from the verifier log.",
    ),
}


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------
def read_text(p) -> str:
    try:
        return Path(p).read_text(errors="replace")
    except OSError:
        return ""


def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return default


def parse_toml_flat(path) -> dict:
    """Very small TOML reader: enough for flat key = value lines in sections."""
    data, section = {}, None
    for line in read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1]
            data.setdefault(section, {})
            continue
        if "=" in line:
            k, v = (s.strip() for s in line.split("=", 1))
            v = v.strip("\"'")
            (data[section] if section else data)[k] = v
    return data


def iso(s):
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def parse_verifier(text: str) -> dict:
    res = {"patch_errors": [], "summary": "", "failing": [], "graded_failed": None, "graded_total": None}
    if not text:
        return res
    lines = text.splitlines()
    for line in lines:
        if "test session starts" in line:
            break
        if line.startswith("error:") or line.startswith("Hunk #") or "FAILED at" in line or "does not apply" in line:
            res["patch_errors"].append(line)
    for line in lines:
        if re.search(r"=+ .*(passed|failed|error).* in [\d.]+s", line):
            res["summary"] = line.strip("= ").strip()
    for i, line in enumerate(lines):
        m = re.match(r"GRADED SELECTORS NOT PASSED \((\d+)/(\d+)\)", line)
        if m:
            res["graded_failed"], res["graded_total"] = int(m.group(1)), int(m.group(2))
            res["failing"] = [s.strip() for s in lines[i + 1:] if s.strip()]
            break
    return res


def trial_record(result_json: str) -> dict:
    d = read_json(result_json, {}) or {}
    tdir = os.path.dirname(result_json)
    vtext = read_text(os.path.join(tdir, "verifier", "test-stdout.txt"))
    reward = ((d.get("verifier_result") or {}).get("rewards") or {}).get("reward")
    ex = d.get("agent_execution") or {}
    s, f = iso(ex.get("started_at", "")), iso(ex.get("finished_at", ""))
    return {
        "task": d.get("task_name"),
        "trial": d.get("trial_name", os.path.basename(tdir)),
        "reward": float(reward) if reward is not None else None,
        "duration_s": (f - s).total_seconds() if s and f else None,
        "parsed": parse_verifier(vtext),
    }


def collect(agent_root: Path) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for rj in glob.glob(str(agent_root / "**" / "result.json"), recursive=True):
        rec = trial_record(rj)
        if rec["task"]:
            out.setdefault(rec["task"], []).append(rec)
    return out


def classify_failure(parsed: dict, f2p: set[str]) -> list[str]:
    fail = set(parsed["failing"])
    keys = []
    if parsed["patch_errors"]:
        keys.append("patch_conflict")
    else:
        f2p_fail = fail & f2p
        if f2p and f2p_fail == f2p:
            keys.append("no_impl")
        elif f2p_fail:
            keys.append("partial")
    if fail - f2p:
        keys.append("regression")
    return keys or ["unknown"]


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------
def build(runs: Path, agent: str, tasks_dir: Path | None) -> dict:
    oracle, nop, ag = collect(runs / "oracle"), collect(runs / "nop"), collect(runs / agent)
    names = sorted(set(oracle) | set(nop) | set(ag))
    tasks = {}
    for name in names:
        skeleton = False
        if tasks_dir:
            meta = parse_toml_flat(tasks_dir / name / "task.toml")
            flat = {k: v for sec in meta.values() if isinstance(sec, dict) for k, v in sec.items()}
            skeleton = str(flat.get("skeleton_required", meta.get("skeleton_required", "false"))).lower() == "true"
        nop_t = (nop.get(name) or [{}])[0]
        f2p = set((nop_t.get("parsed") or {}).get("failing") or [])
        trials = [t for t in ag.get(name, []) if t["reward"] is not None]
        errored = [t for t in ag.get(name, []) if t["reward"] is None]
        passes = sum(1 for t in trials if t["reward"] >= 1.0)
        fails = Counter()
        for t in trials:
            if t["reward"] < 1.0:
                fails.update(classify_failure(t["parsed"], f2p))
        tasks[name] = {
            "name": name,
            "skeleton": skeleton,
            "oracle": (oracle.get(name) or [{}])[0].get("reward"),
            "nop": nop_t.get("reward"),
            "f2p": sorted(f2p),
            "n": len(trials),
            "errored": len(errored),
            "passes": passes,
            "mean": round(sum(t["reward"] for t in trials) / len(trials), 3) if trials else None,
            "fails": fails,
        }
    return tasks


def reliability(t: dict) -> str:
    if t["passes"] == 0:
        return "Unsolved"
    return "Reliable" if t["passes"] == t["n"] else "Intermittent"


def summary_stats(tasks: dict) -> dict:
    ts = list(tasks.values())

    def split(sel):
        sub = [t for t in ts if sel(t)]
        means = [t["mean"] for t in sub if t["mean"] is not None]
        return {
            "n": len(sub),
            "solved": sum(1 for t in sub if t["passes"] > 0),
            "mean": round(sum(means) / len(means), 3) if means else None,
        }

    fail_total = Counter()
    for t in ts:
        fail_total.update(t["fails"])
    return {
        "tasks": len(ts),
        "oracle_pass": sum(1 for t in ts if (t["oracle"] or 0) >= 1.0),
        "nop_pass": sum(1 for t in ts if t["nop"] == 0.0),
        "trials": sum(t["n"] for t in ts),
        "errored": sum(t["errored"] for t in ts),
        "all": split(lambda t: True),
        "skeleton": split(lambda t: t["skeleton"]),
        "no_skeleton": split(lambda t: not t["skeleton"]),
        "fail_modes": fail_total,
    }


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
def to_markdown(tasks: dict, s: dict, agent: str) -> str:
    k = max((t["n"] for t in tasks.values()), default=0)
    lines = [
        f"# Task batch report ({agent})",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Tasks | {s['tasks']} |",
        f"| Oracle gate (reward 1.0) | {s['oracle_pass']}/{s['tasks']} |",
        f"| No-op gate (reward 0.0) | {s['nop_pass']}/{s['tasks']} |",
        f"| Agent trials scored / errored | {s['trials']} / {s['errored']} |",
        f"| Solved at pass@{k} | {s['all']['solved']}/{s['all']['n']} |",
        f"| Skeleton tasks solved | {s['skeleton']['solved']}/{s['skeleton']['n']} (mean reward {s['skeleton']['mean']}) |",
        f"| Non-skeleton tasks solved | {s['no_skeleton']['solved']}/{s['no_skeleton']['n']} (mean reward {s['no_skeleton']['mean']}) |",
        "",
        "## Per task",
        "",
        "| Task | Skeleton | Oracle | No-op | F2P | Passes | Status | Main failure mode |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for t in tasks.values():
        mode = FAIL_DEFS[t["fails"].most_common(1)[0][0]][0] if t["fails"] else "-"
        lines.append(
            f"| {t['name']} | {'yes' if t['skeleton'] else 'no'} | {t['oracle']} | {t['nop']} | {len(t['f2p'])} "
            f"| {t['passes']}/{t['n']} | {reliability(t)} | {mode} |"
        )
    if s["fail_modes"]:
        lines += ["", "## Failure modes (failing attempts, one attempt can have several)", ""]
        for key, v in s["fail_modes"].most_common():
            lines.append(f"- **{FAIL_DEFS[key][0]}**: {v}. {FAIL_DEFS[key][1]}")
    return "\n".join(lines) + "\n"


CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;margin:0;background:#f6f8fb;color:#1f2430}
main{max-width:1100px;margin:0 auto;padding:24px}
h1{font-size:22px}h2{font-size:17px;margin-top:28px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px}
.kpi{background:#fff;border:1px solid #e4e8ef;border-radius:10px;padding:14px}
.kpi .n{font-size:24px;font-weight:700}.kpi .l{font-size:12px;color:#6b7280;text-transform:uppercase}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13.5px}
th,td{padding:8px 10px;border-bottom:1px solid #e4e8ef;text-align:left}
th{background:#f0f3f8;font-size:12px;text-transform:uppercase;color:#43506b}
.p{color:#15924f;font-weight:600}.f{color:#c8312b;font-weight:600}
.cell{display:inline-block;width:13px;height:13px;border-radius:3px;margin-right:2px}
.cp{background:#15924f}.cf{background:#e4675f}
"""


def to_html(tasks: dict, s: dict, agent: str, runs: Path) -> str:
    def gate(v, want):
        if v is None:
            return "n/a"
        ok = v == want
        return f'<span class="{"p" if ok else "f"}">{v}</span>'

    k = max((t["n"] for t in tasks.values()), default=0)
    h = [f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Task batch report</title><style>{CSS}</style></head><body><main>"]
    h.append(f"<h1>Task batch report: {esc(agent)}</h1><p>Source: <code>{esc(str(runs))}</code></p>")
    h.append('<div class="cards">')
    for n, label in [
        (f"{s['oracle_pass']}/{s['tasks']}", "Oracle = 1.0"),
        (f"{s['nop_pass']}/{s['tasks']}", "No-op = 0.0"),
        (f"{s['all']['solved']}/{s['all']['n']}", f"Solved pass@{k}"),
        (f"{s['skeleton']['solved']}/{s['skeleton']['n']}", "Skeleton solved"),
        (f"{s['no_skeleton']['solved']}/{s['no_skeleton']['n']}", "Non-skeleton solved"),
        (f"{s['trials']}/{s['errored']}", "Trials / errored"),
    ]:
        h.append(f'<div class="kpi"><div class="n">{n}</div><div class="l">{label}</div></div>')
    h.append("</div><h2>Per task</h2><table><thead><tr><th>Task</th><th>Skeleton</th><th>Oracle</th><th>No-op</th>"
             "<th>F2P</th><th>Trials</th><th>Status</th><th>Mean</th></tr></thead><tbody>")
    for t in tasks.values():
        strip = "".join(f'<span class="cell {"cp" if i < t["passes"] else "cf"}"></span>' for i in range(t["n"]))
        h.append(f"<tr><td>{esc(t['name'])}</td><td>{'yes' if t['skeleton'] else 'no'}</td>"
                 f"<td>{gate(t['oracle'], 1.0)}</td><td>{gate(t['nop'], 0.0)}</td><td>{len(t['f2p'])}</td>"
                 f"<td>{strip} {t['passes']}/{t['n']}</td><td>{reliability(t)}</td><td>{t['mean']}</td></tr>")
    h.append("</tbody></table>")
    if s["fail_modes"]:
        h.append("<h2>Failure modes</h2><table><thead><tr><th>Mode</th><th>Attempts</th><th>Meaning</th></tr></thead><tbody>")
        for key, v in s["fail_modes"].most_common():
            name, desc = FAIL_DEFS[key]
            h.append(f"<tr><td>{esc(name)}</td><td>{v}</td><td>{esc(desc)}</td></tr>")
        h.append("</tbody></table>")
    h.append("</main></body></html>")
    return "".join(h)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", required=True, type=Path, help="folder holding oracle/, nop/ and the agent folder")
    ap.add_argument("--agent", required=True, help="name of the agent run folder under --runs")
    ap.add_argument("--tasks", type=Path, help="optional folder of task directories (reads task.toml)")
    ap.add_argument("--out", type=Path, default=Path("report.html"))
    ap.add_argument("--md", type=Path, default=Path("summary.md"))
    a = ap.parse_args()

    tasks = build(a.runs, a.agent, a.tasks)
    if not tasks:
        raise SystemExit(f"no result.json files found under {a.runs}")
    s = summary_stats(tasks)
    a.md.write_text(to_markdown(tasks, s, a.agent))
    a.out.write_text(to_html(tasks, s, a.agent, a.runs))
    print(f"{s['tasks']} tasks | oracle {s['oracle_pass']}/{s['tasks']} | nop {s['nop_pass']}/{s['tasks']} | "
          f"solved {s['all']['solved']}/{s['all']['n']} -> {a.md}, {a.out}")


if __name__ == "__main__":
    main()
