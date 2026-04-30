#!/usr/bin/env bash
# llama-cpp-python OpenAI-compatible server with full GPU offload.
# Wraps the LD_LIBRARY_PATH gymnastics needed because the prebuilt CUDA wheel
# expects CUDA 12 runtime, which we vendor via pip (nvidia-cuda-runtime-cu12).
set -euo pipefail
cd "$(dirname "$0")"
source .venv/bin/activate

V=$VIRTUAL_ENV/lib/python3.12/site-packages
export LD_LIBRARY_PATH="$V/torch/lib:$V/nvidia/cuda_runtime/lib:$V/nvidia/cublas/lib:$V/nvidia/cuda_nvrtc/lib:${LD_LIBRARY_PATH:-}"

MODEL=./models/gemma4-e4b-gguf/google_gemma-4-E4B-it-Q4_K_M.gguf

exec python -m llama_cpp.server \
    --model "$MODEL" \
    --model_alias gemma-4-e4b-gguf \
    --host 127.0.0.1 \
    --port 8000 \
    --n_gpu_layers -1 \
    --n_ctx 4096 \
    --n_batch 512 \
    --n_threads 8 \
    --chat_format gemma
