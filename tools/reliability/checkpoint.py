"""Publish and reload stage-boundary checkpoints.

A checkpoint becomes visible only after its files, manifest, and COMPLETE
marker have been flushed and the staging directory has been renamed. Callers
choose the directory. This module does not contact a cluster and does not
inspect protein-design programs.

File and directory fsync are attempted on the real filesystem. Their success
does not by itself prove power-loss atomicity for overlay or NFS.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Mapping

SCHEMA_VERSION = 1
PROGRAM_NAME = "poreva-reliability"
PROGRAM_VERSION = "1.0.0"
RESUME_GRANULARITY = "stage_boundary"
STATE_KINDS = frozenset({"full_compute_state", "stage_result"})

_SENSITIVE_KEY = re.compile(
    r"(?i)(password|passwd|secret|token|credential|authorization|api[-_]?key|private[-_]?key)"
)


class CheckpointError(Exception):
    """Base error for checkpoint publication and recovery."""


class CheckpointIncomplete(CheckpointError):
    """The directory is not a finished checkpoint."""


class CheckpointCorrupt(CheckpointError):
    """A finished checkpoint failed an integrity check."""


class CheckpointIncompatible(CheckpointError):
    """The checkpoint does not match the requested program or configuration."""


def fingerprint_config(config: Mapping[str, Any]) -> str:
    payload = json.dumps(config, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _reject_sensitive(value: Any, path: str = "") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            label = f"{path}.{key}" if path else str(key)
            if _SENSITIVE_KEY.search(str(key)):
                raise CheckpointError(f"拒绝保存敏感字段: {label}")
            _reject_sensitive(item, label)
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _reject_sensitive(item, f"{path}[{index}]")
        return
    if isinstance(value, str) and "PRIVATE KEY" in value:
        raise CheckpointError(f"拒绝保存私钥内容: {path or 'value'}")


def _json_bytes(payload: Any) -> bytes:
    return (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _write_fsync(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def fsync_directory(path: Path) -> str:
    """Fsync a directory and return ok or an errno description."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    except OSError as exc:
        return f"open_error:{exc.errno}:{exc.strerror}"
    try:
        os.fsync(fd)
    except OSError as exc:
        return f"fsync_error:{exc.errno}:{exc.strerror}"
    finally:
        os.close(fd)
    return "ok"


def _chmod_advisory(directory: Path) -> None:
    for path in directory.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        os.chmod(path, 0o444)
    os.chmod(directory, 0o555)


class CheckpointStore:
    def __init__(self, run_dir: Path, *, program_name: str = PROGRAM_NAME, program_version: str = PROGRAM_VERSION):
        self.run_dir = Path(run_dir)
        self.checkpoint_root = self.run_dir / "checkpoints"
        self.program_name = program_name
        self.program_version = program_version

    def save(
        self,
        *,
        run_id: str,
        stage: str,
        progress: Mapping[str, Any],
        state: Mapping[str, Any],
        state_kind: str,
        config_fingerprint: str,
        extra_files: Mapping[str, bytes] | None = None,
        fault: str | None = None,
        pause_before_complete: Path | None = None,
    ) -> dict[str, Any]:
        if state_kind not in STATE_KINDS:
            raise CheckpointError(f"未知 state_kind: {state_kind}")
        if "stage_index" not in progress or not isinstance(progress["stage_index"], int):
            raise CheckpointError("progress.stage_index 必须是整数")
        _reject_sensitive(state)
        _reject_sensitive(dict(progress))
        files = dict(extra_files or {})
        for relative in files:
            parts = Path(relative).parts
            if not relative or relative.startswith("/") or ".." in parts or Path(relative).is_absolute():
                raise CheckpointError(f"非法检查点内路径: {relative}")
        self.checkpoint_root.mkdir(parents=True, exist_ok=True)
        stage_index = int(progress["stage_index"])
        checkpoint_id = f"ckpt-s{stage_index:04d}-{uuid.uuid4().hex[:8]}"
        staging = self.checkpoint_root / f".incoming-{checkpoint_id}"
        final = self.checkpoint_root / checkpoint_id
        if final.exists() or staging.exists():
            raise CheckpointError(f"检查点路径已存在: {checkpoint_id}")
        staging.mkdir()
        try:
            metadata = {
                "schema_version": SCHEMA_VERSION,
                "checkpoint_id": checkpoint_id,
                "run_id": run_id,
                "stage": stage,
                "progress": dict(progress),
                "created_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "program": {"name": self.program_name, "version": self.program_version},
                "config_fingerprint": config_fingerprint,
                "state_kind": state_kind,
                "resume_granularity": RESUME_GRANULARITY,
                "state_path": "state.json",
            }
            blob_map: dict[str, bytes] = {
                "metadata.json": _json_bytes(metadata),
                "state.json": _json_bytes(state),
            }
            for relative, data in files.items():
                blob_map[relative] = data
            for relative, data in blob_map.items():
                _write_fsync(staging / relative, data)
            manifest_files = []
            for relative in sorted(blob_map):
                path = staging / relative
                manifest_files.append(
                    {
                        "path": relative,
                        "bytes": path.stat().st_size,
                        "sha256": sha256_file(path),
                    }
                )
            # manifest.json is sealed by COMPLETE. It is not listed inside itself,
            # because that listing would change the bytes being hashed.
            _write_fsync(
                staging / "manifest.json",
                _json_bytes(
                    {
                        "schema_version": SCHEMA_VERSION,
                        "checkpoint_id": checkpoint_id,
                        "files": manifest_files,
                    }
                ),
            )
            if pause_before_complete is not None:
                _write_fsync(pause_before_complete, b"ready\n")
                release = pause_before_complete.with_suffix(".release")
                while not release.exists():
                    time.sleep(0.02)
            if fault == "raise_before_complete":
                raise CheckpointError("injected failure before COMPLETE")
            if fault == "before_complete":
                os._exit(99)
            complete = {
                "checkpoint_id": checkpoint_id,
                "manifest_sha256": sha256_file(staging / "manifest.json"),
                "resume_granularity": RESUME_GRANULARITY,
            }
            _write_fsync(staging / "COMPLETE", _json_bytes(complete))
            if fault == "before_rename":
                os._exit(99)
            os.rename(staging, final)
        except Exception:
            # Leave the staging directory in place as evidence. Do not mark it
            # complete and do not alter any previously published checkpoint.
            raise
        directory_fsync = fsync_directory(self.checkpoint_root)
        try:
            _chmod_advisory(final)
        except OSError:
            pass
        loaded = self.load(final)
        return {
            "checkpoint_id": checkpoint_id,
            "path": str(final),
            "directory_fsync": directory_fsync,
            "state_kind": loaded["state_kind"],
            "resume_granularity": loaded["resume_granularity"],
        }

    def published_dirs(self) -> list[Path]:
        if not self.checkpoint_root.is_dir():
            return []
        return sorted(
            path
            for path in self.checkpoint_root.iterdir()
            if path.is_dir() and not path.name.startswith(".")
        )

    def incomplete_dirs(self) -> list[Path]:
        if not self.checkpoint_root.is_dir():
            return []
        return sorted(
            path
            for path in self.checkpoint_root.iterdir()
            if path.is_dir() and path.name.startswith(".incoming-")
        )

    def load(
        self,
        directory: Path,
        *,
        expected_fingerprint: str | None = None,
        expected_program: tuple[str, str] | None = None,
    ) -> dict[str, Any]:
        directory = Path(directory)
        if directory.name.startswith("."):
            raise CheckpointIncomplete(f"未发布的临时目录不能恢复: {directory.name}")
        if not directory.is_dir():
            raise CheckpointIncomplete(f"检查点目录不存在: {directory}")
        complete_path = directory / "COMPLETE"
        manifest_path = directory / "manifest.json"
        if not complete_path.is_file() or not manifest_path.is_file():
            raise CheckpointIncomplete(f"检查点未完成，不能恢复: {directory.name}")
        try:
            complete = json.loads(complete_path.read_text(encoding="utf-8"))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise CheckpointCorrupt(f"检查点 JSON 无法解析: {directory.name}") from exc
        actual_manifest_hash = sha256_file(manifest_path)
        if complete.get("manifest_sha256") != actual_manifest_hash:
            raise CheckpointCorrupt(f"COMPLETE 与 manifest 不一致: {directory.name}")
        if manifest.get("checkpoint_id") != complete.get("checkpoint_id"):
            raise CheckpointCorrupt(f"检查点编号不一致: {directory.name}")
        files = manifest.get("files")
        if not isinstance(files, list) or not files:
            raise CheckpointCorrupt(f"manifest 缺少文件列表: {directory.name}")
        seen: set[str] = set()
        for item in files:
            relative = item.get("path")
            if not isinstance(relative, str) or Path(relative).is_absolute() or ".." in Path(relative).parts:
                raise CheckpointCorrupt(f"manifest 路径非法: {directory.name}")
            path = directory / relative
            if relative in seen:
                raise CheckpointCorrupt(f"manifest 路径重复: {relative}")
            seen.add(relative)
            if path.is_symlink() or not path.is_file():
                raise CheckpointCorrupt(f"缺少必要文件: {relative}")
            size = path.stat().st_size
            digest = sha256_file(path)
            if size != item.get("bytes") or digest != item.get("sha256"):
                raise CheckpointCorrupt(f"文件完整性校验失败: {relative}")
        extras = []
        for path in directory.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            relative = str(path.relative_to(directory))
            if relative not in seen and relative not in {"COMPLETE", "manifest.json"}:
                extras.append(relative)
        if extras:
            raise CheckpointCorrupt(f"检查点含未登记文件: {extras}")
        metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
        state = json.loads((directory / "state.json").read_text(encoding="utf-8"))
        if metadata.get("schema_version") != SCHEMA_VERSION:
            raise CheckpointIncompatible(
                f"schema_version 不兼容: {metadata.get('schema_version')}"
            )
        program = metadata.get("program") or {}
        expected_name, expected_version = expected_program or (self.program_name, self.program_version)
        if program.get("name") != expected_name or program.get("version") != expected_version:
            raise CheckpointIncompatible(
                f"程序版本不兼容: {program.get('name')} {program.get('version')}"
            )
        if expected_fingerprint is not None and metadata.get("config_fingerprint") != expected_fingerprint:
            raise CheckpointIncompatible("配置指纹不一致，拒绝恢复")
        if metadata.get("resume_granularity") != RESUME_GRANULARITY:
            raise CheckpointIncompatible(
                f"恢复粒度不支持: {metadata.get('resume_granularity')}"
            )
        return {
            "checkpoint_id": metadata["checkpoint_id"],
            "path": str(directory),
            "run_id": metadata["run_id"],
            "stage": metadata["stage"],
            "progress": metadata["progress"],
            "created_at_utc": metadata["created_at_utc"],
            "program": program,
            "config_fingerprint": metadata["config_fingerprint"],
            "state_kind": metadata["state_kind"],
            "resume_granularity": metadata["resume_granularity"],
            "state": state,
            "directory": directory,
        }

    def latest(
        self,
        *,
        expected_fingerprint: str | None = None,
        expected_program: tuple[str, str] | None = None,
    ) -> dict[str, Any]:
        published = self.published_dirs()
        if not published:
            raise CheckpointIncomplete("没有已完成的检查点，拒绝静默从头开始")
        loaded = [
            self.load(
                path,
                expected_fingerprint=expected_fingerprint,
                expected_program=expected_program,
            )
            for path in published
        ]
        return max(loaded, key=lambda item: (item["progress"]["stage_index"], item["created_at_utc"]))

    def read_file(self, checkpoint: Mapping[str, Any], relative: str) -> bytes:
        path = Path(checkpoint["path"]) / relative
        if path.is_symlink() or not path.is_file():
            raise CheckpointCorrupt(f"检查点内缺少文件: {relative}")
        return path.read_bytes()


def probe_fsync(directory: Path) -> dict[str, str]:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / "fsync-probe.bin"
    _write_fsync(target, b"fsync-probe\n")
    return {"file_fsync": "ok", "directory_fsync": fsync_directory(directory)}
