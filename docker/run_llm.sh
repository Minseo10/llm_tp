#!/bin/bash
# LLM stages (subgoals, MCTS plan sampling, chain-of-thought) with a free local model in place of GPT-4o.
# Starts a llama.cpp server inside the container and sends the upstream requests to it.
#
#   docker run --rm --gpus all -e NVIDIA_DRIVER_CAPABILITIES=all -v "$PWD/models:/models" \
#       llmtp:demo docker/run_llm.sh
#
# MODEL_FILE is downloaded into /models on first use (3.8 GB). DEMO_* variables: see docker/demo.py.
set -euo pipefail
MODEL_FILE="${MODEL_FILE:-Qwen2.5-7B-Instruct-Q3_K_M.gguf}"
MODEL_URL="${MODEL_URL:-https://huggingface.co/bartowski/Qwen2.5-7B-Instruct-GGUF/resolve/main/$MODEL_FILE}"
if [ ! -f "/models/$MODEL_FILE" ]; then
  curl -fL --retry 20 --retry-all-errors -C - -o "/models/$MODEL_FILE.part" "$MODEL_URL"
  mv "/models/$MODEL_FILE.part" "/models/$MODEL_FILE"
fi
LOG="${DEMO_OUT:-$(mktemp -d)}/llama_server.log"
/opt/llama/llama-server -m "/models/$MODEL_FILE" --host 127.0.0.1 --port 8081 \
  -c "${CONTEXT:-32768}" -np 1 -ngl "${GPU_LAYERS:-99}" -fa on -ctk q8_0 -ctv q8_0 > "$LOG" 2>&1 &
SERVER=$!
trap 'kill $SERVER' EXIT
for _ in $(seq 300); do
  curl -fs http://127.0.0.1:8081/health > /dev/null && break
  kill -0 "$SERVER" || { tail -20 "$LOG"; exit 1; }
  sleep 1
done
export DEMO_LLM_URL=http://127.0.0.1:8081
export DEMO_METHODS="${DEMO_METHODS:-symbolic,mcts,cot}"
export DEMO_SUBGOALS="${DEMO_SUBGOALS:-server}" DEMO_PLANS="${DEMO_PLANS:-server}"
python docker/demo.py
