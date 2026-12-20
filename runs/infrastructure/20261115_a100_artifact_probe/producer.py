import pathlib, json, hashlib, subprocess, time, os
root=pathlib.Path(os.environ.get("PROBE_OUTPUT_DIR", "/trisol/output"))
root.mkdir(parents=True,exist_ok=True)
fixture={
 "checkpoint-0001/message.txt": "Artifact transport probe: UTF-8, nested paths, binary and state files.\n".encode(),
 "checkpoint-0001/nested/state.json": (json.dumps({"schema":1,"stage":"test-only","step":7,"values":[1,2,3]},sort_keys=True)+"\n").encode(),
 "checkpoint-0001/payload.bin": bytes(range(256))*256,
 "checkpoint-0001/optimizer.pt": b"TEST FIXTURE ONLY - not a serialized optimizer\n"+bytes(range(256)),
 "root-summary.json": b'{"purpose":"artifact transport only","biological_computation":false}\n'
}
if not os.environ.get("PROBE_FIXTURE_ONLY"):
 info=subprocess.check_output(["nvidia-smi","--query-gpu=name,memory.total","--format=csv,noheader,nounits"],text=True)
 lines=[x for x in info.splitlines() if x.strip()]
 assert len(lines)==1 and "A100" in lines[0], "Expected exactly one A100"
 print("GPU_VERIFIED",info.strip(),flush=True)
for rel,data in fixture.items():
 p=root/rel;p.parent.mkdir(parents=True,exist_ok=True)
 with p.open("wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
checks={k.split("/",1)[1]:{"size":len(v),"sha256":hashlib.sha256(v).hexdigest()} for k,v in fixture.items() if k.startswith("checkpoint-0001/")}
p=root/"checkpoint-0001/checksums.json"
with p.open("w") as f:json.dump(checks,f,sort_keys=True,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
p=root/"checkpoint-0001/COMPLETE"
with p.open("w") as f:f.write("complete\n");f.flush();os.fsync(f.fileno())
print("CHECKPOINT_COMPLETE",json.dumps(checks,sort_keys=True),flush=True)
if not os.environ.get("PROBE_FIXTURE_ONLY"):
 print("Waiting 60 seconds for live checkpoint discovery; no design workload.",flush=True)
 time.sleep(60)
print("PROBE_DONE",flush=True)
