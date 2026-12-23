---
venue: ICRA
year: 2025
repo: Minseo10__llm_tp
url: https://github.com/Minseo10/llm_tp
commit: e8cf02b
paper: "Fast and Accurate Task Planning using Neuro-Symbolic Language Models and Multi-Level Goal Decomposition"
languages: Python
ros: none
upstream_docker: none
replication_files: Dockerfile, .dockerignore, docker/demo.py, docker/llm_shim.py, docker/run_llm.sh
base_image: python:3.9-slim-bookworm
gpu_required: "no (optional: Vulkan GPU for the local language model)"
data: "bundled (26 PDDL problems, one per size; the paper used 30 per size); optional stand-in model Qwen2.5-7B-Instruct Q3_K_M (3.8 GB)"
demo: "Upstream Fast Downward baseline, symbolic subgoal planner and MCTS on the bundled problems, checked with VAL; no LLM: subgoals from a fixed rule, scripted plan samples"
run_command: "docker build -t osrr/minseo10__llm_tp:demo . && docker run --rm --network none osrr/minseo10__llm_tp:demo"
result: partial
result_detail: "GPT-4o (paid) not used. Rule-made subgoals: symbolic planner 26/26 valid (paper 100 %). FD baseline 13/17, so the criterion written beforehand FAILS (4 problems hit the 1000 s limit, also on a faster CPU). Local Qwen2.5-7B stand-in: symbolic 15/18 (barman mostly not run), MCTS 1/26, CoT 0/26"
fixes: "graphviz instead of python-graphviz, which is not on PyPI; Fast Downward 24.06.1 and VAL built from source; requests to api.openai.com answered locally by a wrapper; llama.cpp server for the stand-in model"
image_size: 487 MB
build_minutes: 18
work_minutes: 284
date: "2026-12-23"
---

## Summary

The method asks GPT-4o to split a PDDL goal into subgoals. Each subgoal is solved by Fast Downward ("Symbolic LLM") or
by a tree search over plans sampled from GPT-4o ("MCTS LLM"). GPT-4o is a paid service and was not used, and the
repository has no recorded answers. What ran instead:

- **A. No language model.** The subgoals come from a **fixed rule written for this replication**, which copies the
  pattern of the example in the upstream prompt. The symbolic planner then solves all 26 bundled problems. Fast Downward
  alone solves 13 of the 17 problems at the sizes the paper plots, where the paper reports 100 %.
- **B. Stand-in model.** A free 7B model answers the upstream prompts. Symbolic planner 15/18 (8 barman problems not run), MCTS 1/26,
  chain-of-thought 0/26.

Neither part measures the paper's method with GPT-4o. The criterion written before the first run **fails**, because of
the Fast Downward baseline. The result is **partial**.

While testing we found that all gripper prompts in the repository contain the blocksworld domain (see Limitations).

## Repository

- `scripts/run_fd.py`, `run_subgoal.py`, `run_llm.py`: Fast Downward baseline, the two subgoal planners, chain-of-thought.
- `scripts/subgoal.py`, `tree_generation.py`, `mcts.py`, `tree.py`, `symbolic.py`: the method. `utils/prompts.py`: prompts.
- `experiments/`: example plans for the prompts, and one problem per size for barman, blocksworld and gripper.
- Not included: the other 29 problems per size, recorded answers, results, and the vision and robot parts.

## Steps

1. **Target:** Fig. 3 of the paper (arXiv 2409.19250v2), success rate and planning time against problem size. The paper
   gives no table, so its values below are read from the plot.
2. **Criterion, written before the first run:** (1) Fast Downward gives valid plans at the 17 sizes that
   the paper plots; (2) the symbolic planner with rule-made subgoals gives 26/26 valid plans; (3) at the largest size of
   (1) in each domain, planning by subgoals takes less time than Fast Downward. The local model is only reported.
3. **Image.** Fast Downward 24.06.1 (the release of 2024) and VAL are built from source. The pip pins of `environment.yml`
   install as they are, except `python-graphviz`. The file lists it in its pip section, but it is a conda name that PyPI
   does not have. The PyPI package is `graphviz`, with the same version.
4. **Wrapper.** `docker/llm_shim.py` replaces `requests.post` and runs the unchanged upstream script. Containers ran with
   `--network none`.
5. **Full run A.** Four Fast Downward problems reached the script's limit of 1000 s. A separate verbose run of
   blocksworld 9 shows the first three of the portfolio's four configurations stopping at their time limits (exit code
   23). It was cut off during the fourth. It shared the container with the blocksworld 10 run.
6. **MCTS check, added after step 5 and not part of the criterion.** For each subgoal the wrapper gives three scripted
   samples: a correct plan cut short, an impossible plan and a correct plan. First run: 17/26, all gripper problems
   failed. The wrapper took the domain from the upstream prompt, which is how the wrong domain was found.
   It now reads the domain file: 26/26.
7. **Stand-in model B.** llama.cpp b13636 with Qwen2.5-7B-Instruct Q3_K_M on a Quadro P3000 (about 14 tokens/s),
   temperature 0, `ns` = 3, one run per problem. The first barman run was stopped after size 2, because the model asked
   for impossible subgoals and Fast Downward would have searched for up to 1000 s in each of the other sizes.

## Second check on another machine

Added after the result; the criterion and the result were not changed. The image was built again from this branch on a
faster CPU (i7-11700KF, 3.6 GHz, shared with other jobs) and used 2 cores and at most 16 GB of memory.

- **Default demo:** again PASS, with 12/12 (Fast Downward), 22/22 (symbolic) and 26/26 (MCTS) valid plans. With subgoals
  against Fast Downward alone: barman 3 in 1.8 s and 18 s, blocksworld 8 in 2.1 s and 27 s, gripper 5 in 1.4 s and 23 s.
- **The four Fast Downward problems without a plan**, run one at a time with the unchanged `run_fd.py`: barman 4 and 5,
  blocksworld 9 and 10 again give no plan in 1000 s. In each run all four configurations of the portfolio stop at their time
  limit (exit code 23), none for lack of memory (largest peak 3.8 GB).

So the slow CPU of the first machine does not explain the difference from the paper. The reason is not known. The paper and
the repository do not name the Fast Downward version, and the paper's times are averages of 30 problems, while we have
one problem per size. The part with the local language model was not repeated.

## Result

Default demo:

```
[demo] fd: 12/12 valid plans
[demo] symbolic: 22/22 valid plans
[demo] mcts: 26/26 valid plans
[demo] barman n=3: FD 20.95 s, with subgoals 2.52 s -> faster
[demo] blocksworld n=8: FD 37.22 s, with subgoals 3.17 s -> faster
[demo] gripper n=5: FD 32.49 s, with subgoals 2.42 s -> faster
[demo] RESULT: PASS (reduced sizes; no LLM: rule-made subgoals, scripted plan samples)
```

Full run A against the criterion:

| Item | Paper | Ours | Met |
| --- | --- | --- | --- |
| 1. Fast Downward, valid plans | 100 % | 13/17 (barman 4, 5 and blocksworld 9, 10: no plan in 1000 s) | **no** |
| 2. Symbolic planner, valid plans | 100 % (GPT-4o subgoals) | 26/26 (rule-made subgoals) | yes |
| 3. Faster with subgoals at the largest size | yes | yes in all three domains | yes |

Planning time in seconds. The paper's values are averages of 30 problems read from the plot, so they are approximate, and
the paper says that they include the GPT-4o request. Ours are one problem and have no request.

| Problem | FD, paper | FD, ours | Symbolic, paper | Symbolic, ours |
| --- | --- | --- | --- | --- |
| barman 3 | < 5 | 23 | 5 | 4 |
| barman 4 | 8 | > 1000 | 8 | 11 |
| barman 5 | 320 | > 1000 | 15 | 38 |
| barman 8 | - | - | 158 | 549 |
| barman 10 | - | - | 400 | 1385 |
| blocksworld 8 | 4 | 46 | 14 | 3.3 |
| blocksworld 9 | 54 | > 1000 | 16 | 4.3 |
| blocksworld 10 | 190 | > 1000 | 18 | 5.6 |
| gripper 5 | 8 | 32 | 7 | 2.9 |
| gripper 6 | 125 | 183 | 9 | 4.4 |
| gripper 10 | - | - | 19 | 24 |

The shape agrees: Fast Downward alone grows very fast, and subgoals keep the time low except in barman, where the
symbolic planner grows quickly too. The absolute times do not agree. The first machine is an i7-7700T (2.9 GHz) shared
with other jobs. The load was 1.6 to 3.0 at the start and end of these runs, and up to 11 in between (seen, not saved).
Barman 5 took 38 s in the full run, and 24 and 25 s in the later demo runs. A faster CPU gave the same four
failures (second check above). The authors' Fast Downward version and their other 29 problems are not known.

**Part B, local model** (one run per problem):

| Domain | Symbolic, paper | Symbolic, Qwen 7B | MCTS ns=3, paper (range over n) | MCTS, Qwen 7B | CoT, paper (range over n) | CoT, Qwen 7B |
| --- | --- | --- | --- | --- | --- | --- |
| barman | 100 % | 0/1 (others not run) | 90 to 100 % | 0/9 | 27 to 83 % | 0/9 |
| blocksworld | 100 % | 6/8 | 67 to 100 % | 1/8 | 3 to 90 % | 0/8 |
| gripper | 100 % | 9/9 | 73 to 93 % | 0/9 | 0 to 73 % | 0/9 |
| gripper, right domain in the prompt | - | - | - | 0/9 | - | 0/9 |

- Barman: for 7 of the 9 sizes the model asks for two ingredients in the same shot, which the domain does not allow. For
  sizes 5 and 10 its subgoals are the same as the rule's, but the symbolic planner was not run with them (GPU in use by
  another job).
- Blocksworld 6 and 10 (symbolic): the model rebuilds a stack in the wrong order, so the final plan misses the goal.
- MCTS: 88 of the 156 sampled plans (upstream prompts) break a precondition, and the search stops at the first subgoal
  without a valid sample.

## How to reproduce

```bash
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/Minseo10__llm_tp.git
cd Minseo10__llm_tp
docker build -t osrr/minseo10__llm_tp:demo .

# Default: no LLM, no network, CPU only, about 5 minutes
docker run --rm --network none osrr/minseo10__llm_tp:demo
# All sizes of Fig. 3 (about two hours; up to 4 GB of RAM seen); keep plans and results in out/
mkdir -p out
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/out:/out" -e DEMO_OUT=/out -e DEMO_FULL=1 osrr/minseo10__llm_tp:demo

# Local model in place of GPT-4o: downloads 3.8 GB into models/
mkdir -p models out_llm
docker run --rm --gpus all -e NVIDIA_DRIVER_CAPABILITIES=all --user "$(id -u):$(id -g)" \
  -v "$PWD/models:/models" -v "$PWD/out_llm:/out" -e DEMO_OUT=/out -e DEMO_DOMAINS=gripper \
  osrr/minseo10__llm_tp:demo docker/run_llm.sh
```

The default demo leaves out the slow sizes (Fast Downward: barman above 3, blocksworld above 8, gripper above 5; symbolic:
barman above 6). Its PASS is for that reduced set. The full set, run here one domain at a time (barman alone took
94 minutes), ended in FAIL for barman and blocksworld and PASS for gripper.

## Limitations / notes

- GPT-4o was not used, so the paper's success rates for the LLM methods were not reproduced. With a key, the upstream
  commands in the README apply.
- The rule-made subgoals are always correct, so 26/26 shows that the released planner works with good subgoals, not that a
  language model finds them. The scripted MCTS samples always include a correct plan, for the same reason.
- The bundled problems are one per size, so each cell is one trial, not a rate.
- Not covered: `ns` = 4 and 5, MCTS without goal decomposition (no script option for it), scene description, robots.
- Findings in the upstream code:
  - `utils/prompts.py:838` opens `domain_blocksworld.pddl` in `get_gripper_args`, so all gripper prompts describe the
    wrong domain. Did the paper's gripper results use these prompts? Not known. With our local model it makes no
    difference: 0/9 for MCTS and for CoT, before and after correcting the prompt.
  - `scripts/run_subgoal.py:23-24` starts the clock after the subgoal request, so the printed planning time leaves it
    out. The paper says that its times include subgoal generation.
  - `utils/llm_functions.py:76-89` skips comment lines in the list of actions but not in the list of token
    probabilities. When an answer has a line that starts with `;`, each later action gets the weight of an earlier line.
    A comma inside a comment shifts them too. The prompts ask for plans without comments, so this has no effect if
    GPT-4o obeyed. But the gripper example plans in the same prompts have such lines, and our local model copies them.
    The weights guide the rollouts of the tree search, so this can change the search. Its effect on success rates was
    not measured.
