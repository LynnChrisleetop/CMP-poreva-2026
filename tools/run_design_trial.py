#!/usr/bin/env python3
"""One TNF-alpha BindCraft design on a single GPU, with downloadable checkpoints.

The design timeout is 6 hours. Checkpoints are published by rename under
/trisol/output/checkpoint-NNNN and include a COMPLETE marker. This script does
not submit a second job and does not change the scientific filters.
"""
import csv, hashlib, json, os, shutil, subprocess, threading, time, datetime
from pathlib import Path

OUT = Path('/trisol/output/trial-artifacts')
ROOT = Path('/opt/poreva')
TIMEOUT = '21600'
INTERVAL = 600


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def publish(index):
    final = Path(f'/trisol/output/checkpoint-{index:04d}')
    staging = Path(f'/trisol/output/.incoming-{index:04d}')
    if final.exists() or staging.exists() or not OUT.exists():
        return None
    staging.mkdir()
    copied = 0
    for path in OUT.rglob('*'):
        if not path.is_file():
            continue
        if path.suffix.lower() not in {'.pdb', '.fasta', '.csv', '.json', '.log', '.txt'}:
            continue
        dest = staging / 'trial-artifacts' / path.relative_to(OUT)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        copied += 1
    marker = staging / 'COMPLETE'
    marker.write_text('complete\n')
    os.rename(staging, final)
    print(f'CHECKPOINT_PUBLISHED {final.name} files={copied}', flush=True)
    return str(final)


def monitor(stop, samples, errors, start):
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / 'gpu_samples.csv').open('w', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['utc', 'elapsed_seconds', 'index', 'name', 'memory_used_MiB', 'memory_total_MiB', 'utilization_gpu_percent'])
        while not stop.is_set():
            try:
                result = subprocess.run(
                    ['nvidia-smi', '--query-gpu=index,name,memory.used,memory.total,utilization.gpu', '--format=csv,noheader,nounits'],
                    capture_output=True, text=True, timeout=10)
                if result.returncode:
                    errors.append(result.stderr[-200:])
                for row in csv.reader(result.stdout.splitlines()):
                    if len(row) != 5:
                        continue
                    row = [item.strip() for item in row]
                    writer.writerow([utc(), round(time.monotonic() - start, 2), *row])
                    handle.flush()
                    try:
                        samples.append(float(row[2]))
                    except ValueError:
                        pass
            except Exception as exc:
                errors.append(type(exc).__name__)
            stop.wait(5)


def checkpoints(stop, start):
    index = 1
    while not stop.wait(INTERVAL):
        try:
            publish(index)
            index += 1
        except Exception as exc:
            print(f'CHECKPOINT_ERROR {type(exc).__name__} {exc}', flush=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    source = Path('/trisol/input/datasets/ds-0/1TNF_assembly_ABC.pdb')
    meta = {
        'start_utc': utc(),
        'gpu_count': 1,
        'design_timeout_seconds': int(TIMEOUT),
        'sample_interval_seconds': 5,
        'checkpoint_interval_seconds': INTERVAL,
        'target_sha256': hashlib.sha256(source.read_bytes()).hexdigest() if source.exists() else None,
        'image_ref': os.environ.get('TRIAL_IMAGE_REF'),
        'intent': 'one TNF-alpha design, same filters as the 2026-11-15 trial, 6 hour wall clock, no batch',
    }
    (OUT / 'run_metadata.json').write_text(json.dumps(meta, indent=2) + '\n')
    stop = threading.Event()
    samples, errors = [], []
    threading.Thread(target=monitor, args=(stop, samples, errors, start), daemon=True).start()
    threading.Thread(target=checkpoints, args=(stop, start), daemon=True).start()
    env = dict(os.environ)
    env.update(BINDCRAFT_PYTHON='/opt/bindcraft-env/bin/python', BINDCRAFT_DIR='/opt/BindCraft',
               BINDCRAFT_OUTPUT=str(OUT), BINDCRAFT_TIMEOUT_SECONDS=TIMEOUT,
               XLA_PYTHON_CLIENT_PREALLOCATE='false', OMP_NUM_THREADS='8', PYTHONUNBUFFERED='1', MPLBACKEND='Agg')
    for key in ('JAX_PLATFORMS', 'CUDA_VISIBLE_DEVICES', 'NVIDIA_VISIBLE_DEVICES'):
        env.pop(key, None)
    rc = 99
    try:
        with (OUT / 'runner.log').open('w') as log:
            proc = subprocess.Popen(['/bin/bash', str(ROOT / 'tools/run_bindcraft_smoke.sh')],
                                    env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            for line in proc.stdout:
                print(line, end='', flush=True)
                log.write(line)
                log.flush()
            rc = proc.wait()
    finally:
        stop.set()
        summary = {
            'exit_code': rc,
            'elapsed_seconds': round(time.monotonic() - start, 2),
            'end_utc': utc(),
            'sampled_peak_gpu_memory_MiB': max(samples) if samples else None,
            'gpu_sample_count': len(samples),
            'telemetry_errors': errors[:5],
            'pdb_count': len(list((OUT / 'designs').rglob('*.pdb'))) if (OUT / 'designs').exists() else 0,
        }
        (OUT / 'trial_summary.json').write_text(json.dumps(summary, indent=2) + '\n')
        print('TRIAL_SUMMARY', json.dumps(summary), flush=True)
        try:
            publish(9000)
        except Exception as exc:
            print(f'FINAL_CHECKPOINT_ERROR {type(exc).__name__} {exc}', flush=True)
    raise SystemExit(rc)


if __name__ == '__main__':
    main()
