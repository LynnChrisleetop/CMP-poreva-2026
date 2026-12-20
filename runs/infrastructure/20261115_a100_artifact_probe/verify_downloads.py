import pathlib,json,hashlib,sys,datetime
root=pathlib.Path(__file__).parent
expected=json.loads((root/"expected-manifest.json").read_text())
results={}
for lane in ("model","checkpoint"):
 base=root/("download-"+lane)
 wanted=expected if lane=="model" else {k.split("/",1)[1]:v for k,v in expected.items() if k.startswith("checkpoint-0001/")}
 actual={str(f.relative_to(base)):f for f in base.rglob("*") if f.is_file()} if base.exists() else {}
 missing=sorted(set(wanted)-set(actual));extra=sorted(set(actual)-set(wanted));checks=[]
 for name in sorted(set(wanted)&set(actual)):
  f=actual[name];h=hashlib.sha256(f.read_bytes()).hexdigest();n=f.stat().st_size
  checks.append({"path":name,"bytes":n,"sha256":h,"match":h==wanted[name]["sha256"] and n==wanted[name]["bytes"]})
 results[lane]={"expected_files":len(wanted),"downloaded_files":len(actual),"missing":missing,"extra":extra,"checks":checks,"passed":not missing and all(c["match"] for c in checks)}
results["checked_at_utc"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
results["all_passed"]=all(results[k]["passed"] for k in ("model","checkpoint"))
(root/"verification.json").write_text(json.dumps(results,indent=2)+"\n")
print(json.dumps(results,indent=2))
sys.exit(0 if results["all_passed"] else 1)
