"""RunPod Pod 운영 스크립트 (subcommand 기반).

이 스크립트가 다루는 모든 동작은 idempotent + name-discovery 기반.
Pod ID 파일을 들고 다니지 않으므로 disposable CI agent / 로컬 어디서나
같은 결과.

서브커맨드::

    deploy.py create --image <tag> [--respect-hours] [--dry-run]
        지정한 이미지로 Pod 생성/갱신. Pod 없으면 create, 있고 이미지
        같으면 no-op, 다르면 stop+terminate+create. CI/CD 메인 경로.

    deploy.py stop
        같은 이름의 Pod을 terminate. 야간 정지 cron이 호출.

    deploy.py status
        현재 Pod의 desiredStatus / image / GPU 등 한 줄 요약.

운영 시간 (terminate↔recreate 패턴):
    `create --respect-hours`는 운영 시간 외에 **Pod이 없으면** 생성을
    건너뜀. CI가 야간에 빌드해도 Pod이 생기지 않고, 다음 아침 cron이
    `:latest`로 자연스럽게 띄움. 이미 Pod이 떠 있으면 hours 체크 없이
    이미지 rotate (운영 중 갱신은 항상 진행).

환경변수:
    필수: RUNPOD_API_KEY, KAFKA_BOOTSTRAP_SERVERS (create에서만)
    선택: POD_NAME / POD_GPU_TYPE / POD_CLOUD_TYPE / POD_CONTAINER_DISK_GB
          / POD_VOLUME_GB / MODEL_DEVICE / SURFACE_POLICY
    시간: OPERATING_HOUR_START (기본 9), OPERATING_HOUR_END (기본 19),
          OPERATING_TZ (기본 Asia/Seoul)
"""

from __future__ import annotations

import argparse
import datetime
import logging
import os
import sys
import time
from zoneinfo import ZoneInfo

import runpod

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("runpod-deploy")


DEFAULTS = {
    # POD_NAME 기본값은 speech-worker. conversation-worker / whisper-worker stage는
    # Jenkinsfile에서 POD_NAME=bareun-<role> 로 export해 override.
    "POD_NAME": "bareun-speech-worker",
    "POD_GPU_TYPE": "NVIDIA L4",
    # SECURE = RunPod 데이터센터 (24/7 SLA, ~$0.80/hr L4).
    # COMMUNITY = 개인 호스트 풀 (저렴 ~$0.43/hr, 가용성 변동 큼).
    # 운영 안정성 우선이라 SECURE로 둠. .env에서 override 가능.
    "POD_CLOUD_TYPE": "SECURE",
    "POD_CONTAINER_DISK_GB": "20",
    "POD_VOLUME_GB": "0",
    "MODEL_DEVICE": "auto",
    "SURFACE_POLICY": "l1_plus_process",
    # whisper-worker 전용 env defaults — 다른 Pod 에선 _build_pod_env 가 무시.
    "WHISPER_MODEL_ID": "/models/whisper",
    "WHISPER_DEVICE": "auto",
    "WHISPER_DTYPE": "auto",
    "WHISPER_LANGUAGE": "ko",
    "WHISPER_BEAM_SIZE": "1",
    # 운영 시간 (KST). cron은 이 값과 일치하게 잡아둘 것.
    "OPERATING_HOUR_START": "9",
    "OPERATING_HOUR_END": "19",
    "OPERATING_TZ": "Asia/Seoul",
    # DEFAULT_L1 omitted — L1은 요청 페이로드 기준 (단일 출처).
}


# Pod 식별자 — Jenkins stage 가 POD_NAME 으로 분기 결정. 새 Pod 추가 시 여기만
# 확장.
_SPEECH_POD = "bareun-speech-worker"
_CONVERSATION_POD = "bareun-conversation-worker"
_WHISPER_POD = "bareun-whisper-worker"


# ---------- helpers ----------


def _envv(key: str) -> str:
    return os.environ.get(key, DEFAULTS.get(key, ""))


def _required(key: str) -> str:
    val = os.environ.get(key, "").strip()
    if not val:
        logger.error("required env var %s is empty", key)
        sys.exit(2)
    return val


def _within_operating_hours() -> bool:
    """현재 시각이 운영 시간 내인지. 기본 KST 9~19시."""
    tz = ZoneInfo(_envv("OPERATING_TZ"))
    now_hour = datetime.datetime.now(tz).hour
    start = int(_envv("OPERATING_HOUR_START"))
    end = int(_envv("OPERATING_HOUR_END"))
    return start <= now_hour < end


def _build_pod_env(image: str) -> dict[str, str]:
    """Pod 컨테이너 안에서 워커가 읽을 env.

    POD_NAME 분기:
    * speech-worker / conversation-worker / whisper-worker — 모두 Kafka 통신
      (Track Q 이후). 공통 Kafka env + role 별 토글.

    HF 토큰은 이미지 build-time 에 굽혀 있어 런타임 env 엔 들어가지 않음
    (whisper Pod 의 모델 다운로드 시나리오만 예외).
    """
    pod_name = _envv("POD_NAME")
    if pod_name == _WHISPER_POD:
        # Track Q (2026-05-19): whisper-worker 가 HTTP → Kafka 로 전환.
        # 따라서 다른 워커들과 동일하게 KAFKA_BOOTSTRAP_SERVERS 가 필수.
        env = {
            "KAFKA_BOOTSTRAP_SERVERS": _required("KAFKA_BOOTSTRAP_SERVERS"),
            # 모델 토글 — 이미지에 bake 한 로컬 path 또는 HF repo id.
            "WHISPER_MODEL_ID": _envv("WHISPER_MODEL_ID"),
            "WHISPER_DEVICE": _envv("WHISPER_DEVICE"),
            "WHISPER_DTYPE": _envv("WHISPER_DTYPE"),
            "WHISPER_LANGUAGE": _envv("WHISPER_LANGUAGE"),
            "WHISPER_BEAM_SIZE": _envv("WHISPER_BEAM_SIZE"),
            "DEPLOYED_IMAGE": image,
        }
        # HF_TOKEN 은 build-time 에 굽혔지만, 모델을 런타임 다운로드 하는
        # 시나리오 (WHISPER_MODEL_ID=hf-repo-id) 도 가능하므로 있으면 전달.
        hf = os.environ.get("HF_TOKEN", "").strip()
        if hf:
            env["HF_TOKEN"] = hf
        return env

    # speech / conversation 워커 (기존 동작 보존).
    return {
        "KAFKA_BOOTSTRAP_SERVERS": _required("KAFKA_BOOTSTRAP_SERVERS"),
        "MODEL_DEVICE": _envv("MODEL_DEVICE"),
        "SURFACE_POLICY": _envv("SURFACE_POLICY"),
        # 이미지 tag를 env에 박아두면 로그/메트릭에 버전이 묻어 나옴.
        "DEPLOYED_IMAGE": image,
    }


def _resolve_pod_ports() -> str:
    """RunPod proxy 가 노출할 포트.

    Track Q (2026-05-19) — 세 워커 모두 Kafka outbound 만 사용하므로 proxy
    노출이 필요 없다 (``""``). whisper-worker 의 8004 expose 는 Track K 시절
    HTTP/WS API 를 외부에 hit 시키기 위함이었지만 Kafka 전환 후엔 불필요.
    Pod 내부 ``/actuator/health`` 는 RunPod 의 cluster-internal probe 가 (만약
    필요하면) 별도로 노출 — public proxy 와 무관. ``POD_PORTS`` env 로
    override 가능 (운영 escape hatch).
    """
    override = os.environ.get("POD_PORTS", "").strip()
    if override:
        return override
    return ""


def _find_pod_by_name(name: str) -> dict | None:
    for pod in runpod.get_pods():
        if pod.get("name") == name:
            return pod
    return None


def _pod_current_image(pod: dict) -> str | None:
    return (
        pod.get("imageName")
        or (pod.get("machine") or {}).get("imageName")
        or None
    )


def _wait_for_terminate(pod_id: str, timeout: int = 120) -> None:
    """terminate 후 SDK가 잠시 동안 같은 Pod을 list에 보여주는 race
    회피용 polling."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        existing = next(
            (p for p in runpod.get_pods() if p.get("id") == pod_id), None
        )
        if existing is None:
            return
        time.sleep(2)
    logger.warning("pod %s still present after %ds, proceeding anyway", pod_id, timeout)


# ---------- core actions ----------


def _create_pod(image: str) -> dict:
    env = _build_pod_env(image)
    logger.info(
        "creating pod name=%s image=%s gpu=%s cloud=%s",
        _envv("POD_NAME"),
        image,
        _envv("POD_GPU_TYPE"),
        _envv("POD_CLOUD_TYPE"),
    )
    ports = _resolve_pod_ports()
    logger.info("pod ports=%r", ports if ports else "(none)")
    pod = runpod.create_pod(
        name=_envv("POD_NAME"),
        image_name=image,
        gpu_type_id=_envv("POD_GPU_TYPE"),
        cloud_type=_envv("POD_CLOUD_TYPE"),
        container_disk_in_gb=int(_envv("POD_CONTAINER_DISK_GB")),
        volume_in_gb=int(_envv("POD_VOLUME_GB")),
        env=env,
        # Kafka outbound 만 사용하는 워커는 ports="". whisper-worker 는
        # 8004 (HTTP) 를 RunPod proxy 로 노출.
        ports=ports,
    )
    logger.info("pod created id=%s", pod.get("id"))
    return pod


def _rotate_pod(existing: dict, image: str) -> dict:
    pod_id = existing["id"]
    logger.info("rotating pod %s → image=%s", pod_id, image)
    runpod.stop_pod(pod_id)
    runpod.terminate_pod(pod_id)
    _wait_for_terminate(pod_id)
    return _create_pod(image)


# ---------- subcommands ----------


def cmd_create(args: argparse.Namespace) -> int:
    runpod.api_key = _required("RUNPOD_API_KEY")
    name = _envv("POD_NAME")

    existing = _find_pod_by_name(name)
    current_image = _pod_current_image(existing) if existing else None

    if existing and current_image == args.image:
        logger.info("pod %s already at image=%s — no-op", existing["id"], args.image)
        return 0

    if not existing and args.respect_hours and not _within_operating_hours():
        logger.info(
            "no pod and outside operating hours (%s-%s %s) — skipping create. "
            "Next morning's cron will pick up :latest.",
            _envv("OPERATING_HOUR_START"),
            _envv("OPERATING_HOUR_END"),
            _envv("OPERATING_TZ"),
        )
        return 0

    if args.dry_run:
        action = "rotate" if existing else "create"
        logger.info("[dry-run] %s pod name=%s image=%s", action, name, args.image)
        return 0

    pod = _rotate_pod(existing, args.image) if existing else _create_pod(args.image)
    logger.info(
        "deploy complete id=%s name=%s image=%s",
        pod.get("id"),
        pod.get("name"),
        args.image,
    )
    return 0


def cmd_stop(args: argparse.Namespace) -> int:
    runpod.api_key = _required("RUNPOD_API_KEY")
    name = _envv("POD_NAME")
    existing = _find_pod_by_name(name)
    if existing is None:
        logger.info("no pod with name=%s — nothing to stop", name)
        return 0
    pod_id = existing["id"]
    logger.info("terminating pod %s (name=%s)", pod_id, name)
    if args.dry_run:
        logger.info("[dry-run] would terminate %s", pod_id)
        return 0
    runpod.stop_pod(pod_id)
    runpod.terminate_pod(pod_id)
    _wait_for_terminate(pod_id)
    logger.info("pod terminated id=%s", pod_id)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    runpod.api_key = _required("RUNPOD_API_KEY")
    name = _envv("POD_NAME")
    existing = _find_pod_by_name(name)
    if existing is None:
        print(f"no pod with name={name}")
        return 0
    print(
        f"id={existing.get('id')} "
        f"name={existing.get('name')} "
        f"status={existing.get('desiredStatus')} "
        f"image={_pod_current_image(existing)} "
        f"gpu={(existing.get('machine') or {}).get('gpuDisplayName') or '?'}"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="deploy.py")
    subs = parser.add_subparsers(dest="cmd", required=True)

    p_create = subs.add_parser("create", help="create or rotate the Pod (idempotent)")
    p_create.add_argument("--image", required=True, help="full image ref incl. tag")
    p_create.add_argument(
        "--respect-hours",
        action="store_true",
        help="if no Pod exists and outside operating hours, skip creation",
    )
    p_create.add_argument("--dry-run", action="store_true")
    p_create.set_defaults(func=cmd_create)

    p_stop = subs.add_parser("stop", help="terminate the Pod (cron evening / manual)")
    p_stop.add_argument("--dry-run", action="store_true")
    p_stop.set_defaults(func=cmd_stop)

    p_status = subs.add_parser("status", help="show current Pod state")
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
