"""Headless demo: planning success and time of the upstream planners on the bundled problems (Fig. 3 of the paper).

DEMO_METHODS   comma list of fd, symbolic, mcts, cot           (default fd,symbolic,mcts)
DEMO_DOMAINS   comma list of barman, blocksworld, gripper      (default all)
DEMO_FULL=1    all sizes of the paper's plot: about two hours, up to 1000 s for one Fast Downward problem.
               The default leaves out the slow ones (see DEFAULT_LARGEST) and takes a few minutes.
DEMO_SIZES     comma list that replaces the sizes of every method
               (at small sizes Fast Downward alone is faster, so the result line is then FAIL)
DEMO_NS        plans sampled per subgoal in mcts               (default 3)
DEMO_OUT       folder for plans, results.csv and logs          (default: a temporary one)

See docker/llm_shim.py for who answers the LLM requests. The default uses no language model.
"""
import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FD = "/opt/downward/fast-downward.py"
PLANNER = "seq-opt-fdss-1"
LARGEST = 10
SMALLEST = {"barman": 2, "blocksworld": 3, "gripper": 2}
# Largest size for which the paper plots a Fast Downward time.
FD_LARGEST = {"barman": 5, "blocksworld": 10, "gripper": 6}
DEFAULT_LARGEST = {"fd": {"barman": 3, "blocksworld": 8, "gripper": 5}, "symbolic": {"barman": 6}}


def sizes_for(method, domain):
    if os.environ.get("DEMO_SIZES"):
        return [int(s) for s in os.environ["DEMO_SIZES"].split(",") if int(s) >= SMALLEST[domain]]
    largest = FD_LARGEST[domain] if method == "fd" else LARGEST
    if os.environ.get("DEMO_FULL") != "1":
        largest = DEFAULT_LARGEST.get(method, {}).get(domain, largest)
    return list(range(SMALLEST[domain], largest + 1))


def command(method, domain, size):
    shim = [sys.executable, str(REPO / "docker" / "llm_shim.py")]
    common = ["--domain", domain, "--sizes", str(size)]
    if method == "fd":
        return [sys.executable, "run_fd.py", *common, "--planner", PLANNER, "--path", FD]
    if method == "cot":
        return [*shim, "run_llm.py", "--model", "gpt-4o", "--temperature", "0.0", *common]
    args = [*shim, "run_subgoal.py", "--model", "gpt-4o", "--temperature", "0.0", *common]
    if method == "symbolic":
        return [*args, "--subgoal_planner", "symbolic-llm", "--planner", PLANNER, "--path", FD]
    return [*args, "--subgoal_planner", "mcts-llm", "--ns", os.environ.get("DEMO_NS", "3")]


def plan_file(work, method, domain, size):
    folder = {"fd": PLANNER, "symbolic": "symbolic-llm", "mcts": "mcts-llm", "cot": "cot"}[method]
    suffix = f"_N{os.environ.get('DEMO_NS', '3')}" if method == "mcts" else ""
    return work / "experiments" / domain / "plan" / folder / f"{domain}{size}_1{suffix}.pddl"


def run_one(work, method, domain, size):
    start = time.perf_counter()
    env = dict(os.environ, DEMO_RECORD=str(work / f"answers_{method}_{domain}.jsonl"))
    done = subprocess.run(command(method, domain, size), cwd=work / "scripts", env=env, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    wall = time.perf_counter() - start
    with open(work / f"log_{method}_{domain}.txt", "a", encoding="utf-8") as f:
        f.write(f"===== {method} {domain} {size}\n{done.stdout}\n")
    # Time as printed by the upstream script (subgoal generation is not in it).
    found = re.search(r"(?:Planning time:|Planning Time:|Average planning time:) ([\d.]+)", done.stdout)
    plan = plan_file(work, method, domain, size)
    valid, actions = False, 0
    if plan.exists():
        actions = sum(line.startswith("(") for line in plan.read_text(encoding="utf-8").splitlines())
        check = subprocess.run(["Validate", str(work / "domains" / f"domain_{domain}.pddl"),
                                str(work / "experiments" / domain / "problem" / f"{domain}{size}_1.pddl"), str(plan)],
                               text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        valid = "Plan valid" in check.stdout
    return {"method": method, "domain": domain, "n": size, "valid": valid, "actions": actions,
            "planning_s": round(float(found.group(1)), 2) if found else "", "wall_s": round(wall, 2)}


def verdict(rows):
    """Criterion: every plan valid, and symbolic faster than FD at the largest size that FD ran.

    When FD finds no plan, the wall time of its attempt is a lower bound of its planning time.
    """
    ok = bool(rows) and all(r["valid"] for r in rows)
    times = {(r["method"], r["domain"], r["n"]): r["planning_s"] or r["wall_s"] for r in rows}
    solved = {(r["method"], r["domain"], r["n"]) for r in rows if r["valid"]}
    for domain in SMALLEST:
        ran = [n for (m, d, n) in times if m == "fd" and d == domain and ("symbolic", d, n) in times]
        if ran:
            n = max(ran)
            fd, sym = times["fd", domain, n], times["symbolic", domain, n]
            faster = ("symbolic", domain, n) in solved and sym < fd
            fd_text = f"{fd} s" if ("fd", domain, n) in solved else f"no plan in {fd} s"
            result = 'faster' if faster else 'NOT faster'
            print(f"[demo] {domain} n={n}: FD {fd_text}, with subgoals {sym} s -> {result}")
            ok = ok and faster
    return ok


def main():
    out = Path(os.environ.get("DEMO_OUT") or tempfile.mkdtemp(prefix="llm_tp_"))
    work = out / "work"
    for name in ("scripts", "utils", "domains", "experiments"):
        shutil.copytree(REPO / name, work / name)
    shutil.copy(REPO / "config.json", work)
    methods = os.environ.get("DEMO_METHODS", "fd,symbolic,mcts").split(",")
    domains = os.environ.get("DEMO_DOMAINS", ",".join(SMALLEST)).split(",")
    sources = os.environ.get("DEMO_SUBGOALS", "rule"), os.environ.get("DEMO_PLANS", "script")
    print(f"[demo] subgoals: {sources[0]}, plans: {sources[1]}, output: {out}")
    rows = []
    with open(out / "results.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, ["method", "domain", "n", "valid", "actions", "planning_s", "wall_s"])
        writer.writeheader()
        for method in methods:
            for domain in domains:
                for size in sizes_for(method, domain):
                    row = run_one(work, method, domain, size)
                    rows.append(row)
                    writer.writerow(row)
                    f.flush()
                    print(f"[demo] {method:9s}{domain:12s} n={size:<3d} {'valid' if row['valid'] else 'INVALID':8s}"
                          f"{row['actions']:4d} actions  planning {row['planning_s']} s  (wall {row['wall_s']} s)")
    for method in methods:
        mine = [r["valid"] for r in rows if r["method"] == method]
        print(f"[demo] {method}: {sum(mine)}/{len(mine)} valid plans")
    if "server" in (os.environ.get("DEMO_SUBGOALS"), os.environ.get("DEMO_PLANS")):
        print("[demo] RESULT: REPORT ONLY (stand-in language model, not the GPT-4o of the paper)")
        return 0
    ok = verdict(rows)
    scope = "all sizes of the paper's plot" if os.environ.get("DEMO_FULL") == "1" else "reduced sizes"
    print(f"[demo] RESULT: {'PASS' if ok else 'FAIL'} ({scope}; no LLM: rule-made subgoals, scripted plan samples)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
