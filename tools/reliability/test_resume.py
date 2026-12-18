"""Cross-process resume tests for the generic checkpoint store."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from checkpoint import CheckpointCorrupt, CheckpointIncomplete, CheckpointStore, fingerprint_config, probe_fsync
from verify_tree import load_manifest, verify_tree

HERE = Path(__file__).resolve().parent
JOB = HERE / "numeric_job.py"
VERIFY = HERE / "verify_tree.py"
ROOT = HERE.parents[1]
PROBE = ROOT / "runs/infrastructure/20261115_a100_artifact_probe"
SEED = 20261115
STAGES = 4
STEPS = 30


def run_numeric(run_dir: Path, run_id: str, **flags: object) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        str(JOB),
        "--run-dir",
        str(run_dir),
        "--run-id",
        run_id,
        "--seed",
        str(flags.get("seed", SEED)),
        "--stages",
        str(STAGES),
        "--steps-per-stage",
        str(STEPS),
    ]
    if flags.get("resume"):
        command.append("--resume")
    if "stop_after_stage" in flags:
        command.extend(["--stop-after-stage", str(flags["stop_after_stage"])])
    if flags.get("fault"):
        command.extend(["--fault", str(flags["fault"]), "--fault-stage", str(flags["fault_stage"])])
    if flags.get("pause_before_complete"):
        command.extend(
            [
                "--pause-before-complete",
                str(flags["pause_before_complete"]),
                "--pause-stage",
                str(flags.get("pause_stage", 0)),
            ]
        )
    env = dict(os.environ)
    env["PYTHONPATH"] = str(HERE) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return subprocess.run(command, capture_output=True, text=True, env=env, timeout=60)


def comparable(run_dir: Path) -> dict:
    final = json.loads((run_dir / "final_result.json").read_text(encoding="utf-8"))
    stages = []
    for path in sorted((run_dir / "stages").glob("stage-*.json")):
        stages.append(json.loads(path.read_text(encoding="utf-8")))
    processes = [
        json.loads(line)
        for line in (run_dir / "processes.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    return {"final": final, "stages": stages, "processes": processes}


def stat_signature(path: Path) -> dict:
    info = path.stat()
    return {"ino": info.st_ino, "mtime_ns": info.st_mtime_ns, "size": info.st_size, "sha256_bytes": path.read_bytes()}


def case_filesystem(evidence: Path) -> dict:
    personal = probe_fsync(evidence / "fsync-personal")
    overlay = probe_fsync(Path("/tmp/poreva-reliability-fsync"))
    sample = evidence / "chmod-probe.bin"
    sample.write_bytes(b"original\n")
    os.chmod(sample, 0o444)
    root_overwrite = False
    try:
        sample.write_bytes(b"changed-by-root\n")
        root_overwrite = True
    except PermissionError:
        root_overwrite = False
    nobody_script = evidence / "nobody_write.py"
    nobody_target = evidence / "nobody-target.bin"
    nobody_target.write_bytes(b"sealed\n")
    os.chmod(evidence, 0o755)
    os.chmod(nobody_target, 0o444)
    nobody_script.write_text(
        "from pathlib import Path\n"
        "p=Path(%r)\n"
        "try:\n p.write_bytes(b'nobody\\n')\n print('WROTE')\n"
        "except PermissionError:\n print('DENIED')\n" % str(nobody_target),
        encoding="utf-8",
    )
    os.chmod(nobody_script, 0o755)
    nobody = subprocess.run(
        ["setpriv", "--reuid=nobody", "--regid=nogroup", "--init-groups", "--inh-caps=-all", sys.executable, str(nobody_script)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    return {
        "personal_nfs": personal,
        "overlay_tmp": overlay,
        "root_bypasses_mode_0444": root_overwrite,
        "nobody_write_stdout": nobody.stdout.strip(),
        "nobody_exit": nobody.returncode,
        "claim": "fsync 返回值只说明系统调用结果；不据此声称 overlay 或 NFS 在断电时具备原子性。root 可以绕过 0444 权限，不可变性由 API 保证。",
    }


def spawn_numeric(run_dir: Path, run_id: str, **flags: object) -> subprocess.Popen[str]:
    command = [
        sys.executable,
        str(JOB),
        "--run-dir",
        str(run_dir),
        "--run-id",
        run_id,
        "--seed",
        str(flags.get("seed", SEED)),
        "--stages",
        str(STAGES),
        "--steps-per-stage",
        str(STEPS),
    ]
    if "stop_after_stage" in flags:
        command.extend(["--stop-after-stage", str(flags["stop_after_stage"])])
    if flags.get("pause_before_complete"):
        command.extend(
            [
                "--pause-before-complete",
                str(flags["pause_before_complete"]),
                "--pause-stage",
                str(flags.get("pause_stage", 0)),
            ]
        )
    return subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def case_visibility(evidence: Path) -> dict:
    run_dir = evidence / "cases" / "visibility"
    if run_dir.exists():
        shutil.rmtree(run_dir)
    pause = evidence / "visibility.pause"
    pause.unlink(missing_ok=True)
    pause.with_suffix(".release").unlink(missing_ok=True)
    child = spawn_numeric(run_dir, "visibility", stop_after_stage=0, pause_before_complete=pause, pause_stage=0)
    deadline = time.time() + 20
    while not pause.exists():
        if child.poll() is not None:
            stderr = child.stderr.read() if child.stderr else ""
            return {"passed": False, "reason": "child exited before pause", "stderr": stderr[-1000:], "exit_code": child.returncode}
        if time.time() > deadline:
            child.kill()
            return {"passed": False, "reason": "pause timeout"}
        time.sleep(0.02)
    store = CheckpointStore(run_dir)
    during = {
        "published": [path.name for path in store.published_dirs()],
        "incomplete": [path.name for path in store.incomplete_dirs()],
    }
    incomplete_error = None
    try:
        if store.incomplete_dirs():
            store.load(store.incomplete_dirs()[0])
    except CheckpointIncomplete as exc:
        incomplete_error = str(exc)
    pause.with_suffix(".release").write_text("go\n", encoding="utf-8")
    stdout, stderr = child.communicate(timeout=20)
    after = [store.load(path)["checkpoint_id"] for path in store.published_dirs()]
    return {
        "passed": during["published"] == []
        and len(during["incomplete"]) == 1
        and incomplete_error is not None
        and child.returncode == 86
        and len(after) == 1,
        "during": during,
        "incomplete_rejected": incomplete_error,
        "exit_code": child.returncode,
        "published_after": after,
        "stderr": (stderr or "")[-500:],
        "stdout": (stdout or "")[-200:],
    }


def case_baseline(evidence: Path) -> dict:
    run_dir = evidence / "cases" / "A_baseline"
    completed = run_numeric(run_dir, "A")
    result = comparable(run_dir)
    computed = result["processes"][0]["computed_stages"]
    return {
        "passed": completed.returncode == 0 and computed == [0, 1, 2, 3] and len(result["stages"]) == 4,
        "exit_code": completed.returncode,
        "stderr": completed.stderr[-500:],
        "final_value": result["final"]["value"],
        "computed_stages": computed,
    }


def _resume_pair(evidence: Path, name: str, stop_after: int) -> dict:
    run_dir = evidence / "cases" / name
    first = run_numeric(run_dir, name, stop_after_stage=stop_after)
    before = {path.name: stat_signature(path) for path in sorted((run_dir / "stages").glob("stage-*.json"))}
    second = run_numeric(run_dir, name, resume=True)
    after = {path.name: stat_signature(path) for path in sorted((run_dir / "stages").glob("stage-*.json"))}
    result = comparable(run_dir)
    preserved = []
    for filename, signature in before.items():
        preserved.append(filename in after and after[filename]["ino"] == signature["ino"] and after[filename]["sha256_bytes"] == signature["sha256_bytes"])
    return {
        "run_dir": str(run_dir),
        "first_exit": first.returncode,
        "second_exit": second.returncode,
        "second_stderr": second.stderr[-500:],
        "processes": result["processes"],
        "final": result["final"],
        "stage_count": len(result["stages"]),
        "preserved_prior_stage_files": all(preserved),
        "prior_stage_count": len(before),
    }


def case_resume(evidence: Path, baseline: dict) -> dict:
    report = _resume_pair(evidence, "B_resume", 1)
    processes = report["processes"]
    passed = (
        report["first_exit"] == 86
        and report["second_exit"] == 0
        and processes[0]["computed_stages"] == [0, 1]
        and processes[1]["computed_stages"] == [2, 3]
        and processes[1]["resumed_from"]
        and report["final"]["value"] == baseline["final_value"]
        and report["stage_count"] == 4
        and report["preserved_prior_stage_files"]
    )
    report["passed"] = passed
    report["compared_with_baseline_value"] = baseline["final_value"]
    return report


def case_kill_during_write(evidence: Path, baseline: dict) -> dict:
    run_dir = evidence / "cases" / "C_partial"
    first = run_numeric(run_dir, "C", fault="before_complete", fault_stage=1, stop_after_stage=3)
    store = CheckpointStore(run_dir)
    published = []
    load_error = None
    try:
        published = [store.load(path)["progress"]["stage_index"] for path in store.published_dirs()]
    except (CheckpointCorrupt, CheckpointIncomplete) as exc:
        load_error = str(exc)
    partial_load = None
    try:
        if store.incomplete_dirs():
            store.load(store.incomplete_dirs()[0])
    except CheckpointIncomplete as exc:
        partial_load = str(exc)
    stage0 = stat_signature(run_dir / "stages" / "stage-0000.json")
    second = run_numeric(run_dir, "C", resume=True)
    stage0_after = stat_signature(run_dir / "stages" / "stage-0000.json")
    result = comparable(run_dir)
    resumed = next(item for item in result["processes"] if item.get("resumed_from"))
    killed = next(item for item in result["processes"] if item.get("exit_code") == 99)
    passed = (
        first.returncode == 99
        and published == [0]
        and partial_load is not None
        and second.returncode == 0
        and result["final"]["value"] == baseline["final_value"]
        and killed["computed_stages"] == [0, 1]
        and resumed["computed_stages"] == [1, 2, 3]
        and stage0["ino"] == stage0_after["ino"]
        and stage0["sha256_bytes"] == stage0_after["sha256_bytes"]
        and (run_dir / "stages" / "stage-0001.json").is_file()
    )
    return {
        "passed": passed,
        "first_exit": first.returncode,
        "published_stage_indexes_before_resume": published,
        "published_load_error": load_error,
        "partial_rejected": partial_load,
        "incomplete_dirs": [path.name for path in store.incomplete_dirs()],
        "second_exit": second.returncode,
        "second_stderr": second.stderr[-500:],
        "killed_computed_stages": killed["computed_stages"],
        "resumed_computed_stages": resumed["computed_stages"],
        "final_matches_baseline": result["final"]["value"] == baseline["final_value"],
        "stage0_inode_unchanged": stage0["ino"] == stage0_after["ino"],
    }


def case_corrupt(evidence: Path) -> dict:
    run_dir = evidence / "cases" / "D_corrupt"
    first = run_numeric(run_dir, "D", stop_after_stage=0)
    store = CheckpointStore(run_dir)
    target = store.published_dirs()[0] / "state.json"
    os.chmod(target, 0o644)
    os.chmod(target.parent, 0o755)
    target.unlink()
    second = run_numeric(run_dir, "D", resume=True)
    return {
        "passed": first.returncode == 86 and second.returncode == 3 and "CORRUPT" in second.stderr,
        "first_exit": first.returncode,
        "second_exit": second.returncode,
        "stderr": second.stderr[-500:],
    }


def case_incompatible(evidence: Path) -> dict:
    run_dir = evidence / "cases" / "E_incompatible"
    first = run_numeric(run_dir, "E", stop_after_stage=0)
    second = run_numeric(run_dir, "E", resume=True, seed=SEED + 1)
    fresh_fingerprint = fingerprint_config(
        {"draw_limit": 1000003, "modulus": 2147483647, "seed": SEED + 1, "stages": STAGES, "steps_per_stage": STEPS}
    )
    return {
        "passed": first.returncode == 86 and second.returncode == 4 and "INCOMPATIBLE" in second.stderr,
        "first_exit": first.returncode,
        "second_exit": second.returncode,
        "stderr": second.stderr[-500:],
        "changed_fingerprint": fresh_fingerprint,
    }


def case_no_repeat(evidence: Path, baseline: dict) -> dict:
    report = _resume_pair(evidence, "F_no_repeat", 0)
    processes = report["processes"]
    passed = (
        report["first_exit"] == 86
        and report["second_exit"] == 0
        and processes[0]["computed_stages"] == [0]
        and processes[1]["computed_stages"] == [1, 2, 3]
        and processes[1]["projected"].get("0") == "unchanged"
        and report["final"]["value"] == baseline["final_value"]
        and report["preserved_prior_stage_files"]
        and report["stage_count"] == 4
    )
    report["passed"] = passed
    return report


def case_failed_save_keeps_previous(evidence: Path) -> dict:
    run_dir = evidence / "cases" / "raise_keeps_previous"
    first = run_numeric(run_dir, "keep", stop_after_stage=0)
    store = CheckpointStore(run_dir)
    before = store.load(store.published_dirs()[0])
    before_hash = (Path(before["path"]) / "state.json").read_bytes()
    second = run_numeric(run_dir, "keep", resume=True, fault="raise_before_complete", fault_stage=1)
    after_dirs = [path.name for path in store.published_dirs()]
    after_hash = (Path(before["path"]) / "state.json").read_bytes()
    return {
        "passed": first.returncode == 86
        and second.returncode == 2
        and after_dirs == [Path(before["path"]).name]
        and before_hash == after_hash
        and len(store.incomplete_dirs()) == 1,
        "first_exit": first.returncode,
        "second_exit": second.returncode,
        "published": after_dirs,
        "stderr": second.stderr[-400:],
    }


def case_existing_probe_downloads(evidence: Path) -> dict:
    manifest = load_manifest(PROBE / "expected-manifest.json")
    checkpoint = verify_tree(PROBE / "download-checkpoint", manifest, key_prefix="checkpoint-0001/")
    model = verify_tree(PROBE / "download-model", manifest, key_prefix="")
    (evidence / "existing-checkpoint-verification.json").write_text(json.dumps(checkpoint, indent=2) + "\n", encoding="utf-8")
    (evidence / "existing-model-verification.json").write_text(json.dumps(model, indent=2) + "\n", encoding="utf-8")
    model_missing = set(model["missing"])
    return {
        "passed": checkpoint["passed"] and not model["passed"] and "checkpoint-0001/message.txt" in model_missing and model["checks"][0]["path"] == "root-summary.json",
        "checkpoint_passed": checkpoint["passed"],
        "checkpoint_files": checkpoint["downloaded_files"],
        "automatic_output_model_passed_as_full_tree": model["passed"],
        "automatic_output_model_missing_count": len(model["missing"]),
        "automatic_output_model_present": [item["path"] for item in model["checks"] if item["match"]],
        "note": "自动输出模型缺少检查点目录是已观察到的行为。本项要求校验器报告失败，而不是改预期。",
    }


def main() -> int:
    evidence = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs/infrastructure/20261115_reliability_cpu"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "cases").mkdir(exist_ok=True)
    filesystem = case_filesystem(evidence)
    visibility = case_visibility(evidence)
    baseline = case_baseline(evidence)
    resume = case_resume(evidence, baseline)
    partial = case_kill_during_write(evidence, baseline)
    corrupt = case_corrupt(evidence)
    incompatible = case_incompatible(evidence)
    no_repeat = case_no_repeat(evidence, baseline)
    keep = case_failed_save_keeps_previous(evidence)
    probe = case_existing_probe_downloads(evidence)
    # RNG equality is covered by final value plus the stored rng in final_result.
    baseline_rng = comparable(evidence / "cases" / "A_baseline")["final"]["rng"]
    resume_rng = resume["final"]["rng"]
    resume["rng_matches_baseline"] = resume_rng == baseline_rng
    resume["passed"] = resume["passed"] and resume_rng == baseline_rng
    partial["rng_matches_baseline"] = comparable(evidence / "cases" / "C_partial")["final"]["rng"] == baseline_rng
    partial["passed"] = partial["passed"] and partial["rng_matches_baseline"]
    report = {
        "filesystem": filesystem,
        "visibility": visibility,
        "A_baseline": baseline,
        "B_cross_process_resume": {k: v for k, v in resume.items() if k != "final"},
        "C_kill_during_checkpoint_write": partial,
        "D_deleted_required_file": corrupt,
        "E_incompatible_config": incompatible,
        "F_do_not_repeat_completed_stage": {k: v for k, v in no_repeat.items() if k not in {"final", "processes"}},
        "failed_save_keeps_previous_checkpoint": keep,
        "existing_probe_download_check": probe,
        "resume_granularity": "stage_boundary",
        "gpu_allocated": False,
        "formal_design_executed": False,
    }
    report["F_do_not_repeat_completed_stage"]["resumed_from"] = no_repeat["processes"][1]["resumed_from"]
    report["F_do_not_repeat_completed_stage"]["computed_stages"] = [
        item["computed_stages"] for item in no_repeat["processes"]
    ]
    report["B_cross_process_resume"]["rng_matches_baseline"] = resume["rng_matches_baseline"]
    flags = [
        visibility["passed"],
        baseline["passed"],
        resume["passed"],
        partial["passed"],
        corrupt["passed"],
        incompatible["passed"],
        no_repeat["passed"],
        keep["passed"],
        probe["passed"],
        filesystem["personal_nfs"]["file_fsync"] == "ok",
    ]
    report["all_passed"] = all(flags)
    (evidence / "resume-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"all_passed": report["all_passed"], "flags": flags}, ensure_ascii=False))
    return 0 if report["all_passed"] else 1


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    raise SystemExit(main())
