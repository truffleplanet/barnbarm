"""Idempotent RunPod Pod deploy script.

Wraps the RunPod SDK so CI can roll a new image without anyone touching
the RunPod web console. The script is **stateless** — it discovers the
existing Pod by name rather than carrying a Pod ID file around, so it
plays nicely with disposable CI agents.

Usage::

    python deploy.py --image <dockerhub>/bareun-ai-worker:<tag>

Environment (required):
    RUNPOD_API_KEY              RunPod API key with Pod write access.
    KAFKA_BOOTSTRAP_SERVERS     Forwarded into the Pod env so the worker
                                can reach GCP Kafka.

Environment (optional):
    POD_NAME                    Pod name in RunPod, default "bareun-ai-worker".
    POD_GPU_TYPE                GPU id, default "NVIDIA L4".
    POD_CLOUD_TYPE              "COMMUNITY" (cheap) | "SECURE", default
                                "COMMUNITY".
    POD_CONTAINER_DISK_GB       Container disk size, default 20.
    POD_VOLUME_GB               Persistent volume size, default 0 (off).
    MODEL_DEVICE / SURFACE_POLICY / DEFAULT_L1
                                Pass-through to the worker (see
                                BE/ai-worker/.env.example).

Idempotency strategy:
    1. List Pods, find one matching POD_NAME.
    2. If found and image identical → exit (no-op).
    3. If found and image differs → stop+terminate, then create new.
    4. If not found → create new.

The script intentionally treats Pod replacement as the only update path.
RunPod's update API doesn't change a running container's image; a full
rotate is the supported pattern.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import time

import runpod

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("runpod-deploy")


# Defaults tuned for our workload — see ai-worker DEPLOY.md for the
# rationale (L4 24GB fits wav2vec2 + 4× concurrency comfortably).
DEFAULTS = {
    "POD_NAME": "bareun-ai-worker",
    "POD_GPU_TYPE": "NVIDIA L4",
    # SECURE = RunPod 데이터센터 (24/7 SLA, ~$0.80/hr L4).
    # COMMUNITY = 개인 호스트 풀 (저렴 ~$0.43/hr, 가용성 변동 큼).
    # 운영 안정성 우선이라 SECURE로 둠. .env에서 override 가능.
    "POD_CLOUD_TYPE": "SECURE",
    "POD_CONTAINER_DISK_GB": "20",
    "POD_VOLUME_GB": "0",
    "MODEL_DEVICE": "auto",
    "SURFACE_POLICY": "l1_only",
    # DEFAULT_L1 intentionally omitted — L1 belongs on the request
    # payload, not the server. Falling back to a Pod-wide default would
    # silently apply wrong L1 patterns to every request.
}


def _envv(key: str) -> str:
    return os.environ.get(key, DEFAULTS.get(key, ""))


def _required(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if not val:
        logger.error("required env var %s is empty", key)
        sys.exit(2)
    return val


def _build_pod_env(image: str) -> dict[str, str]:
    """Env vars injected into the Pod. Kafka bootstrap is the only
    secret-ish piece — the HF token is already baked into the image so
    the Pod runs with no HF access at all."""
    return {
        # Kafka — same value the EC2 ai-service uses for outbound.
        "KAFKA_BOOTSTRAP_SERVERS": _required("KAFKA_BOOTSTRAP_SERVERS"),
        # Pipeline tuning — see ai-worker .env.example.
        "MODEL_DEVICE": _envv("MODEL_DEVICE"),
        "SURFACE_POLICY": _envv("SURFACE_POLICY"),
        # Tracing — embed the deployed image tag so logs/metrics carry
        # the version forward without a separate config push.
        "DEPLOYED_IMAGE": image,
    }


def _find_pod_by_name(name: str) -> dict | None:
    """RunPod SDK's `get_pods()` returns every Pod in the workspace;
    we filter client-side because the SDK has no name filter."""
    for pod in runpod.get_pods():
        if pod.get("name") == name:
            return pod
    return None


def _pod_current_image(pod: dict) -> str | None:
    """Image is buried under a couple of nested keys depending on SDK
    version; try both shapes."""
    return (
        pod.get("imageName")
        or (pod.get("machine") or {}).get("imageName")
        or None
    )


def _wait_for_terminate(pod_id: str, timeout: int = 120) -> None:
    """Block until the Pod is fully gone — RunPod sometimes accepts a
    create call while the old Pod is still tearing down and races."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        existing = next(
            (p for p in runpod.get_pods() if p.get("id") == pod_id), None
        )
        if existing is None:
            return
        time.sleep(2)
    logger.warning("pod %s still present after %ds, proceeding anyway", pod_id, timeout)


def create_pod(image: str) -> dict:
    env = _build_pod_env(image)
    logger.info(
        "creating pod name=%s image=%s gpu=%s cloud=%s",
        _envv("POD_NAME"),
        image,
        _envv("POD_GPU_TYPE"),
        _envv("POD_CLOUD_TYPE"),
    )
    pod = runpod.create_pod(
        name=_envv("POD_NAME"),
        image_name=image,
        gpu_type_id=_envv("POD_GPU_TYPE"),
        cloud_type=_envv("POD_CLOUD_TYPE"),
        container_disk_in_gb=int(_envv("POD_CONTAINER_DISK_GB")),
        volume_in_gb=int(_envv("POD_VOLUME_GB")),
        env=env,
        # Keep ports closed by default — speech traffic comes over Kafka,
        # not HTTP. /actuator/health is exposed only inside the container.
        ports="",
    )
    logger.info("pod created id=%s", pod.get("id"))
    return pod


def rotate_pod(existing: dict, image: str) -> dict:
    pod_id = existing["id"]
    logger.info("rotating pod %s → image=%s", pod_id, image)
    runpod.stop_pod(pod_id)
    runpod.terminate_pod(pod_id)
    _wait_for_terminate(pod_id)
    return create_pod(image)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True, help="full image ref incl. tag")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print what would happen without calling RunPod",
    )
    args = parser.parse_args()

    runpod.api_key = _required("RUNPOD_API_KEY")
    name = _envv("POD_NAME")

    existing = _find_pod_by_name(name)
    current_image = _pod_current_image(existing) if existing else None

    if existing and current_image == args.image:
        logger.info("pod %s already running image=%s — no-op", existing["id"], args.image)
        return 0

    if args.dry_run:
        action = "rotate" if existing else "create"
        logger.info("[dry-run] %s pod name=%s image=%s", action, name, args.image)
        return 0

    if existing:
        pod = rotate_pod(existing, args.image)
    else:
        pod = create_pod(args.image)

    logger.info(
        "deploy complete id=%s name=%s image=%s",
        pod.get("id"),
        pod.get("name"),
        args.image,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
