#!/usr/bin/env python3
import json, subprocess, time
jid = "2122004547021836288"
seen = set()
heart = 0
while True:
    job = json.loads(subprocess.check_output(["trisol", "train", "get", jid, "-o", "json"], text=True))
    status = job.get("status")
    logs = subprocess.run(["trisol", "train", "logs", jid, "--history", "--tail", "80"], capture_output=True, text=True)
    lines = (logs.stdout or "").splitlines()
    for line in lines:
        interesting = None
        if line.startswith("Starting trajectory:"):
            interesting = "TRAJECTORY " + line
        elif line.startswith("Stage "):
            interesting = "STAGE " + line
        elif "Initial trajectory pLDDT" in line or "Severe clashes" in line or "took:" in line:
            interesting = "REJECT " + line.strip()
        elif "SyntaxError" in line or "Traceback" in line or "TRIAL_SUMMARY" in line:
            interesting = "ERROR " + line.strip()[:300]
        if interesting and interesting not in seen:
            seen.add(interesting)
            print(interesting, flush=True)
    heart += 1
    if heart % 5 == 0:
        tail = next((ln for ln in reversed(lines) if ln[:2].isdigit() and " loss " in ln), "")
        print(f"HEARTBEAT status={status} cost_minor={job.get('total_cost_minor')} step={tail[:180]}", flush=True)
    if status in ("failed", "succeeded", "canceled"):
        print(f"JOB_TERMINAL status={status} message={job.get('message')} cost_minor={job.get('total_cost_minor')}", flush=True)
        break
    time.sleep(180)
