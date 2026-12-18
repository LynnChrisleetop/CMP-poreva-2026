"""Deterministic numeric iteration used to test checkpoint resume.

The workload is a modular recurrence driven by random.Random. It is not a
biological model. Resume is supported only at stage boundaries, and only from
a checkpoint whose state_kind is full_compute_state.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from pathlib import Path

from checkpoint import (
    PROGRAM_NAME,
    PROGRAM_VERSION,
    CheckpointCorrupt,
    CheckpointError,
    CheckpointIncompatible,
    CheckpointIncomplete,
    CheckpointStore,
    fingerprint_config,
    sha256_bytes,
)

MODULUS = 2_147_483_647
DRAW_LIMIT = 1_000_003


def export_rng(rng: random.Random) -> dict:
    version, state, gauss = rng.getstate()
    return {"version": version, "state": list(state), "gauss": gauss}


def import_rng(payload: dict) -> random.Random:
    rng = random.Random()
    rng.setstate((payload["version"], tuple(payload["state"]), payload["gauss"]))
    return rng


def config_from_args(args: argparse.Namespace) -> dict:
    return {
        "seed": args.seed,
        "stages": args.stages,
        "steps_per_stage": args.steps_per_stage,
        "modulus": MODULUS,
        "draw_limit": DRAW_LIMIT,
    }


def stage_payload(stage_index: int, value: int, steps_completed: int, token: str) -> bytes:
    return (
        json.dumps(
            {
                "stage_index": stage_index,
                "steps_completed": steps_completed,
                "value": value,
                "write_token": token,
            },
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode("utf-8")


def project_file(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        existing = path.read_bytes()
        if existing != data:
            raise CheckpointCorrupt(f"已有阶段产物与检查点不一致: {path}")
        return "unchanged"
    temporary = path.with_name(path.name + f".tmp-{os.getpid()}")
    with temporary.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    os.rename(temporary, path)
    return "created"


def probe_gpu() -> dict:
    binary = "/usr/bin/nvidia-smi"
    path = Path(binary)
    if not path.is_file() or path.stat().st_size == 0:
        return {
            "sampled": False,
            "sample_count": 0,
            "sample_peak_mib": None,
            "reason": "nvidia-smi 不存在或为空文件；本次没有分配 GPU",
        }
    return {
        "sampled": False,
        "sample_count": 0,
        "sample_peak_mib": None,
        "reason": "数值恢复测试不采集 GPU；避免把不可用采样写成峰值",
    }


def append_record(run_dir: Path, record: dict) -> None:
    target = run_dir / "processes.jsonl"
    with target.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def run_job(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    config = config_from_args(args)
    fingerprint = fingerprint_config(config)
    store = CheckpointStore(run_dir)
    started = time.time()
    record = {
        "pid": os.getpid(),
        "start_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
        "program": {"name": PROGRAM_NAME, "version": PROGRAM_VERSION},
        "config_fingerprint": fingerprint,
        "resumed_from": None,
        "computed_stages": [],
        "projected": {},
        "stage_elapsed_seconds": {},
        "gpu": probe_gpu(),
        "queue_seconds": None,
        "image_pull_seconds": None,
        "archive_seconds": None,
        "timing_scope": "local_process",
    }
    payloads: dict[int, bytes] = {}
    if args.resume:
        checkpoint = store.latest(expected_fingerprint=fingerprint)
        if checkpoint["state_kind"] != "full_compute_state":
            raise CheckpointIncompatible(
                "该检查点只包含阶段结果，没有完整计算状态，不能当作断点续跑"
            )
        state = checkpoint["state"]
        rng = import_rng(state["rng"])
        value = int(state["value"])
        next_stage = int(checkpoint["progress"]["stage_index"]) + 1
        record["resumed_from"] = checkpoint["checkpoint_id"]
        for index in range(next_stage):
            relative = f"files/stage-{index:04d}.json"
            payloads[index] = store.read_file(checkpoint, relative)
            action = project_file(run_dir / "stages" / f"stage-{index:04d}.json", payloads[index])
            record["projected"][str(index)] = action
            if action != "unchanged":
                # Restoring a missing projection from the sealed checkpoint is
                # not a recomputation. Creating it is recorded separately.
                pass
    else:
        if store.published_dirs() or store.incomplete_dirs():
            raise CheckpointError("运行目录已有检查点；新运行请使用新的 run_dir，或显式 --resume")
        rng = random.Random(args.seed)
        value = 0
        next_stage = 0
    for stage_index in range(next_stage, args.stages):
        stage_started = time.perf_counter()
        for _ in range(args.steps_per_stage):
            value = (value * DRAW_LIMIT + rng.randrange(1, DRAW_LIMIT)) % MODULUS
        token = f"{fingerprint[:12]}-stage-{stage_index}"
        payloads[stage_index] = stage_payload(
            stage_index,
            value,
            (stage_index + 1) * args.steps_per_stage,
            token,
        )
        record["computed_stages"].append(stage_index)
        record["stage_elapsed_seconds"][str(stage_index)] = round(time.perf_counter() - stage_started, 6)
        extra = {f"files/stage-{index:04d}.json": payloads[index] for index in range(stage_index + 1)}
        state = {
            "value": value,
            "rng": export_rng(rng),
            "stage_sha256": {str(index): sha256_bytes(payloads[index]) for index in range(stage_index + 1)},
        }
        progress = {
            "stage_index": stage_index,
            "stages_total": args.stages,
            "steps_completed": (stage_index + 1) * args.steps_per_stage,
            "steps_total": args.stages * args.steps_per_stage,
        }
        fault = args.fault if args.fault and args.fault_stage == stage_index else None
        pause = (
            Path(args.pause_before_complete)
            if args.pause_before_complete and args.pause_stage == stage_index
            else None
        )
        if fault in {"before_complete", "before_rename"}:
            _finish(run_dir, record, started, 99)
        store.save(
            run_id=args.run_id,
            stage=f"stage-{stage_index}",
            progress=progress,
            state=state,
            state_kind="full_compute_state",
            config_fingerprint=fingerprint,
            extra_files=extra,
            fault=fault,
            pause_before_complete=pause,
        )
        for index, data in payloads.items():
            action = project_file(run_dir / "stages" / f"stage-{index:04d}.json", data)
            record["projected"][str(index)] = action
        if args.stop_after_stage is not None and stage_index == args.stop_after_stage:
            _finish(run_dir, record, started, 86)
            return 86
    final = {
        "value": value,
        "rng": export_rng(rng),
        "stages": args.stages,
        "steps": args.stages * args.steps_per_stage,
        "config_fingerprint": fingerprint,
        "state_kind": "full_compute_state",
        "resume_granularity": "stage_boundary",
    }
    final_bytes = (json.dumps(final, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    project_file(run_dir / "final_result.json", final_bytes)
    _finish(run_dir, record, started, 0)
    return 0


def _finish(run_dir: Path, record: dict, started: float, exit_code: int) -> None:
    ended = time.time()
    record["end_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ended))
    record["elapsed_seconds"] = round(ended - started, 6)
    record["exit_code"] = exit_code
    append_record(run_dir, record)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="确定性数值迭代的阶段保存测试作业")
    parser.add_argument("--run-dir", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--stages", type=int, required=True)
    parser.add_argument("--steps-per-stage", type=int, required=True)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--stop-after-stage", type=int)
    parser.add_argument("--fault", choices=["before_complete", "before_rename", "raise_before_complete"])
    parser.add_argument("--fault-stage", type=int, default=-1)
    parser.add_argument("--pause-before-complete")
    parser.add_argument("--pause-stage", type=int)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run_job(args)
    except CheckpointIncompatible as exc:
        print(f"INCOMPATIBLE {exc}", file=sys.stderr)
        return 4
    except CheckpointCorrupt as exc:
        print(f"CORRUPT {exc}", file=sys.stderr)
        return 3
    except CheckpointIncomplete as exc:
        print(f"INCOMPLETE {exc}", file=sys.stderr)
        return 3
    except CheckpointError as exc:
        print(f"CHECKPOINT_ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
