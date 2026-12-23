"""Run one upstream script (run_subgoal.py, run_llm.py) with its GPT-4o requests answered locally.

    cd scripts && python ../docker/llm_shim.py run_subgoal.py --model gpt-4o --domain barman ...

utils/llm_functions.py posts to api.openai.com. This wrapper replaces requests.post, so no request leaves the
machine, and then runs the unchanged script. The source of the answers is chosen per kind of request:

    DEMO_SUBGOALS = rule | server     (L-Model: subgoal generation)
    DEMO_PLANS    = script | server   (L-Policy: plan sampling for MCTS)
    The chain-of-thought baseline always needs a server.

rule    fixed rule that copies the pattern of the example in the upstream subgoal prompt. It is NOT a language model.
script  three samples made with Fast Downward: a plan cut short, an impossible plan and a correct plan. It only
        checks the tree search, because a correct plan is always among the samples.
server  OpenAI-compatible server at DEMO_LLM_URL (docker/run_llm.sh starts llama.cpp there).

The upstream gripper prompts contain the text of the blocksworld domain (utils/prompts.py:838). They are sent as they
are, unless DEMO_FIX_GRIPPER=1, which puts the gripper domain there.

DEMO_RECORD, if set, is a JSON-lines file that receives every answer.
"""
import json
import os
import re
import runpy
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

REAL_POST = requests.post
FD = "/opt/downward/fast-downward.py"


def kind_of(messages):
    system = messages[0]["content"]
    if "generating PDDL subgoals" in system:
        return "subgoals"
    if "different plan PDDL" in system:
        return "plans"
    return "cot"


def rule_subgoals(question):
    """One subgoal per cocktail or ball; for blocks: clear one stack, then rebuild it block by block."""
    goal = question[question.index("(:goal"):]
    atoms = [a.split() for a in re.findall(r"\(([\w-]+(?: [\w-]+)+)\)", goal)]
    if atoms[0][0] in ("contains", "at"):
        groups = [[a] for a in atoms]
    else:
        above = {a[2]: a[1] for a in atoms if a[0] == "on"}
        groups = []
        for _, block, table in (a for a in atoms if a[0] == "on-table"):
            stack = [block]
            while stack[-1] in above:
                stack.append(above[stack[-1]])
            groups.append([["clear", b] for b in sorted(stack)] + [["clear-table", table]])
            groups.append([["on-table", block, table]])
            groups += [[["on", up, down]] for down, up in zip(stack, stack[1:])]
    lines = []
    for i, group in enumerate(groups, 1):
        lines += [f"Subgoal {i}:", "(:goal (and " + "".join("(" + " ".join(a) + ")" for a in group) + "))", ""]
    return "\n".join(lines)


def domain_text(name):
    return (Path("..") / "domains" / f"domain_{name}.pddl").read_text(encoding="utf-8")


def scripted_plans(question):
    """Three plan samples for one subgoal problem, in the format that the upstream prompt asks for."""
    problem = question[question.index("(define (problem"):]
    problem = problem[:matching_end(problem)]
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "domain.pddl").write_text(domain_text(sys.argv[sys.argv.index("--domain") + 1]), encoding="utf-8")
        (folder / "problem.pddl").write_text(problem, encoding="utf-8")
        subprocess.run([sys.executable, FD, "--alias", "lama-first", "--plan-file", "plan", "domain.pddl",
                        "problem.pddl"], cwd=folder, stdout=subprocess.DEVNULL, check=True)
        lines = (folder / "plan").read_text(encoding="utf-8").splitlines()
    plan = [line for line in lines if line.startswith("(")]
    samples = [plan[:-1], plan[:1] * 2 + plan[1:], plan]
    return "\n".join("\n".join(["Plan PDDL:", *sample]) for sample in samples)


def matching_end(text):
    """Index after the parenthesis that closes the first one, ignoring PDDL comments."""
    depth = 0
    comment = False
    for i, char in enumerate(text):
        if char == ";":
            comment = True
        elif char == "\n":
            comment = False
        elif not comment and char in "()":
            depth += 1 if char == "(" else -1
            if depth == 0:
                return i + 1
    raise ValueError("unbalanced PDDL")


def completion(text):
    """OpenAI-style reply. One token per line, all with the same probability: there is no model to take it from."""
    tokens = [{"token": line + "\n", "logprob": -0.1} for line in text.split("\n")]
    return {"choices": [{"finish_reason": "stop", "message": {"content": text}, "logprobs": {"content": tokens}}]}


class Answer:
    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def post(_url, headers=None, json=None, **_kwargs):  # same signature as the upstream call
    del headers  # holds the API key placeholder: never forwarded
    body = {k: v for k, v in json.items() if v is not None}
    kind = kind_of(body["messages"])
    if os.environ.get("DEMO_FIX_GRIPPER") == "1" and "gripper" in sys.argv:
        system = body["messages"][0]
        system["content"] = system["content"].replace(domain_text("blocksworld"), domain_text("gripper"))
    source = os.environ.get("DEMO_SUBGOALS", "rule") if kind == "subgoals" else os.environ.get("DEMO_PLANS", "script")
    start = time.perf_counter()
    if source == "rule" and kind == "subgoals":
        data = completion(rule_subgoals(body["messages"][1]["content"]))
    elif source == "script" and kind == "plans":
        data = completion(scripted_plans(body["messages"][1]["content"]))
    elif source == "server":
        body["seed"] = 0
        reply = REAL_POST(os.environ["DEMO_LLM_URL"] + "/v1/chat/completions", json=body, timeout=1800)
        reply.raise_for_status()
        data = reply.json()
    else:
        raise RuntimeError(f"no answer source for a '{kind}' request")
    record(kind, source, body, data, time.perf_counter() - start)
    return Answer(data)


def record(kind, source, body, data, seconds):
    path = os.environ.get("DEMO_RECORD")
    if not path:
        return
    choice = data["choices"][0]
    entry = {"kind": kind, "source": source, "seconds": round(seconds, 3), "usage": data.get("usage"),
             "finish": choice["finish_reason"], "question": body["messages"][-1]["content"],
             "answer": choice["message"]["content"]}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


if __name__ == "__main__":
    requests.post = post
    sys.argv = sys.argv[1:]
    sys.path.insert(0, os.getcwd())
    runpy.run_path(sys.argv[0], run_name="__main__")
