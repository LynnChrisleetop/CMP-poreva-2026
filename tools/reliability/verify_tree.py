"""Compare a downloaded directory with an expected size and SHA-256 manifest.

Exit status is 0 only when every expected file is present, no unexpected file
is present, and every size and hash matches. A zero exit from a downloader is
not accepted as a substitute for this check.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_files(root: Path) -> dict[str, Path]:
    files = {}
    for path in root.rglob("*"):
        if path.is_symlink():
            files[str(path.relative_to(root))] = path
            continue
        if path.is_file():
            files[str(path.relative_to(root))] = path
    return files


def verify_tree(actual: Path, expected: dict[str, dict], *, key_prefix: str = "") -> dict:
    actual = Path(actual)
    wanted = {}
    for key, meta in expected.items():
        if key_prefix and not key.startswith(key_prefix):
            continue
        relative = key[len(key_prefix) :] if key_prefix else key
        if not relative:
            continue
        wanted[relative] = meta
    found = _relative_files(actual) if actual.is_dir() else {}
    missing = sorted(set(wanted) - set(found))
    extra = sorted(set(found) - set(wanted))
    checks = []
    for relative in sorted(set(wanted) & set(found)):
        path = found[relative]
        if path.is_symlink() or not path.is_file():
            checks.append({"path": relative, "match": False, "reason": "not_a_regular_file"})
            continue
        size = path.stat().st_size
        digest = sha256_file(path)
        checks.append(
            {
                "path": relative,
                "bytes": size,
                "sha256": digest,
                "match": size == wanted[relative]["bytes"] and digest == wanted[relative]["sha256"],
            }
        )
    mismatched = [item["path"] for item in checks if not item["match"]]
    return {
        "actual": str(actual),
        "expected_files": len(wanted),
        "downloaded_files": len(found),
        "missing": missing,
        "extra": extra,
        "mismatched": mismatched,
        "checks": checks,
        "passed": not missing and not extra and not mismatched and bool(wanted),
        "download_exit_code_is_not_sufficient": True,
    }


def load_manifest(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "files" in payload and isinstance(payload["files"], list):
        return {item["path"]: {"bytes": item["bytes"], "sha256": item["sha256"]} for item in payload["files"]}
    if isinstance(payload, dict):
        return payload
    raise ValueError("无法识别的清单格式")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按 SHA-256 清单校验目录")
    parser.add_argument("--actual", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--key-prefix", default="")
    parser.add_argument("--report", required=True)
    args = parser.parse_args(argv)
    report = verify_tree(Path(args.actual), load_manifest(Path(args.manifest)), key_prefix=args.key_prefix)
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("passed", "expected_files", "downloaded_files", "missing", "extra", "mismatched")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
