"""Download a ready Trisol checkpoint or model, then verify SHA-256.

The second positional argument of `trisol model download` is a path inside
the model, not a local directory. Local destinations always go through
--output. This tool does not submit training jobs.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from verify_tree import load_manifest, verify_tree

_SECRET = re.compile(
    r"(?i)(X-Amz-[A-Za-z0-9-]+=)[^&\s]+|((?:authorization|bearer|access_token|signature|token)[=: ]+)[^\s]+"
)


def redact(text: str) -> str:
    return _SECRET.sub(lambda match: (match.group(1) or "") + "REDACTED", text)


def run_download(command: list[str], log_path: Path) -> int:
    completed = subprocess.run(command, capture_output=True, text=True)
    log_path.write_text(redact(completed.stdout + "\n" + completed.stderr), encoding="utf-8")
    return completed.returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="下载已就绪产物并校验 SHA-256")
    subparsers = parser.add_subparsers(dest="kind", required=True)

    checkpoint = subparsers.add_parser("checkpoint")
    checkpoint.add_argument("--job", required=True)
    checkpoint.add_argument("--checkpoint", required=True)
    checkpoint.add_argument("--output", required=True)
    checkpoint.add_argument("--manifest", required=True)
    checkpoint.add_argument("--key-prefix", default="")
    checkpoint.add_argument("--report", required=True)

    model = subparsers.add_parser("model")
    model.add_argument("--ref", required=True, help="name:version；不要附加模型内路径")
    model.add_argument("--output", required=True)
    model.add_argument("--manifest", required=True)
    model.add_argument("--key-prefix", default="")
    model.add_argument("--report", required=True)

    args = parser.parse_args(argv)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)
    log_path = Path(args.report).with_suffix(".download.log")
    if args.kind == "checkpoint":
        command = [
            "trisol",
            "--no-input",
            "train",
            "checkpoint",
            "download",
            args.job,
            args.checkpoint,
            "--output",
            str(output),
        ]
    else:
        if " " in args.ref or args.ref.count(":") > 1:
            print("模型引用必须是 name 或 name:version", file=sys.stderr)
            return 2
        command = ["trisol", "--no-input", "model", "download", args.ref, "--output", str(output)]
    exit_code = run_download(command, log_path)
    report = verify_tree(output, load_manifest(Path(args.manifest)), key_prefix=args.key_prefix)
    report["download_exit_code"] = exit_code
    report["download_command_kind"] = args.kind
    report["passed"] = exit_code == 0 and report["passed"]
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "download_exit_code": exit_code,
                "integrity_passed": report["passed"],
                "missing": report["missing"],
                "extra": report["extra"],
                "mismatched": report["mismatched"],
            },
            ensure_ascii=False,
        )
    )
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
