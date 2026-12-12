#!/usr/bin/env python3
import csv,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; DATA=ROOT/"dataset"
def main(path):
 with (DATA/"marketing_requests.csv").open(encoding="utf-8-sig",newline="") as f: req={x["case_id"]:x for x in csv.DictReader(f)}
 with Path(path).open(encoding="utf-8-sig",newline="") as f: rows=list(csv.DictReader(f))
 seen=set(); verdict=[]
 for r in rows:
  cid=r["case_id"]; errors=[]
  if cid not in req: errors.append("unknown case")
  if cid in seen: errors.append("duplicate case")
  seen.add(cid); data={}
  for k in ["allocations_json","decision_metrics_json","creative_recommendations_json","comparisons_json","evidence_refs_json"]:
   try:
    data[k]=json.loads(r[k])
    if not isinstance(data[k],list): errors.append(k+" must be array")
   except Exception: errors.append(k+" invalid JSON")
  try:
   alloc=data.get("allocations_json",[]); total=sum(float(x["allocation_usd"]) for x in alloc); left=float(r["unallocated_budget_usd"])
   if cid in req and total>float(req[cid]["budget_usd"])+.01: errors.append("budget exceeded")
   if cid in req and abs(total+left-float(req[cid]["budget_usd"]))>.02: errors.append("budget mismatch")
   for x in alloc:
    if not x.get("ad_variant_id") or not x.get("scope",{}).get("scope_id"): errors.append("allocation missing identifiers")
  except Exception: errors.append("allocation schema error")
  verdict.append((cid,"PASS" if not errors else "FAIL","; ".join(errors) if errors else "Contract and budget arithmetic passed; semantic decisions require review."))
 missing=sorted(set(req)-seen); report=ROOT/"code/evaluation/evaluation.md"
 with report.open("w",encoding="utf-8") as f:
  f.write("# Evaluation results\n\nRequests: "+str(len(req))+"; output rows: "+str(len(rows))+"; missing: "+str(len(missing))+".\n\n")
  f.write("Checks output coverage, JSON arrays, allocation structure, and budget arithmetic. This does not prove semantic correctness.\n\n| case_id | verdict | reason |\n|---|---|---|\n")
  for x in verdict: f.write("| "+" | ".join(x)+" |\n")
  if missing: f.write("\nMissing cases: "+", ".join(missing))
 print("Evaluated "+str(len(rows))+"/"+str(len(req))+" rows.")
if __name__=="__main__": main(sys.argv[1] if len(sys.argv)>1 else ROOT/"output.csv")
