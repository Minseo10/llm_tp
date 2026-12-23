# Headless demo of "Fast and Accurate Task Planning using Neuro-Symbolic Language Models and
# Multi-level Goal Decomposition" (ICRA 2025): Fast Downward + VAL + the upstream scripts.
#
#   docker build -t llmtp:demo .
#   docker run --rm --network none llmtp:demo  # no LLM, no network, CPU only
#   docker run --rm -v "$PWD/out:/out" -e DEMO_OUT=/out \
#       --user "$(id -u):$(id -g)" llmtp:demo  # keep plans and results
#
# The paper uses GPT-4o (paid API). The default demo sends no request: the subgoals come from a fixed rule
# (docker/llm_shim.py). docker/run_llm.sh runs the LLM stages with a free local model instead.
FROM python:3.9-slim-bookworm AS build
RUN apt-get update \
 && apt-get install -y --no-install-recommends bison ca-certificates cmake curl flex g++ make \
 && rm -rf /var/lib/apt/lists/*
ARG JOBS=2
# Fast Downward: the release of the paper's year (2024).
ARG FD_TAG=release-24.06.1
RUN mkdir /opt/downward && curl -fsSL --retry 8 --retry-all-errors \
      "https://codeload.github.com/aibasel/downward/tar.gz/refs/tags/${FD_TAG}" \
    | tar xz -C /opt/downward --strip-components=1 \
 && cd /opt/downward && python build.py "-j${JOBS}" release \
 && mkdir -p /out/builds/release && cp -r builds/release/bin /out/builds/release/ \
 && cp -r fast-downward.py driver LICENSE.md /out/
# VAL, the plan validator called by scripts/symbolic.py as "Validate".
ARG VAL_COMMIT=3c7a1f330bdab0ba28a4762bb45c3f06c27fb6d4
RUN mkdir /opt/val && curl -fsSL --retry 8 --retry-all-errors \
      "https://codeload.github.com/KCL-Planning/VAL/tar.gz/${VAL_COMMIT}" \
    | tar xz -C /opt/val --strip-components=1 \
 && cmake -S /opt/val -B /opt/val/build -DCMAKE_BUILD_TYPE=Release \
 && cmake --build /opt/val/build -j "${JOBS}" --target Validate \
 && mkdir /out/val && find /opt/val/build \( -name Validate -o -name 'libVAL.so*' \) -type f -exec cp {} /out/val/ \;

FROM python:3.9-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates curl libegl1 libgomp1 libvulkan1 libxext6 \
 && rm -rf /var/lib/apt/lists/*
COPY environment.yml /tmp/environment.yml
# The pip pins of environment.yml. "python-graphviz" is a conda name; on PyPI the package is "graphviz".
RUN sed -n 's/^ *- \([^=]*==[^=]*\)$/\1/p' /tmp/environment.yml | sed 's/^python-graphviz/graphviz/' > /tmp/req.txt \
 && pip install --no-cache-dir -r /tmp/req.txt
COPY --from=build /out /opt/downward
RUN mv /opt/downward/val/Validate /usr/local/bin/ \
 && find /opt/downward/val -name 'libVAL.so*' -exec mv {} /usr/local/lib/ \; && ldconfig

# Local model server, used only by docker/run_llm.sh (Vulkan build: NVIDIA/AMD/Intel GPU, or CPU).
ARG LLAMA_CPP=b13636
RUN mkdir /opt/llama && curl -fsSL --retry 8 --retry-all-errors \
      "https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_CPP}/llama-${LLAMA_CPP}-bin-ubuntu-vulkan-x64.tar.gz" \
    | tar xz -C /opt/llama --strip-components=1 \
 && mkdir -p /etc/vulkan/icd.d \
 && echo '{"file_format_version": "1.0.0", "ICD": {"library_path": "libEGL_nvidia.so.0", "api_version": "1.3"}}' \
      > /etc/vulkan/icd.d/nvidia_icd.json

COPY . /opt/llm_tp
RUN useradd -m planner
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/llm_tp
USER planner
CMD ["python", "docker/demo.py"]
