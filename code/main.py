#!/usr/bin/env python3
"""Evidence-first deterministic baseline for HackerRank Orchestrate."""
import argparse,csv,json,sqlite3
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parents[1]; DATA=ROOT/"dataset"
FIELDS=["case_id","allocations_json","unallocated_budget_usd","decision_metrics_json","creative_recommendations_json","comparisons_json","evidence_refs_json","rationale"]
def query(db,sql,args=()):
 with sqlite3.connect(DATA/db) as c:
  c.row_factory=sqlite3.Row
  return [dict(x) for x in c.execute(sql,args)]
def dump(x): return json.dumps(x,ensure_ascii=False,separators=(",",":"))
def plan(c):
 cutoff=c["as_of"]; cid=c["case_id"]
 scopes=query("case_scopes.sqlite","SELECT * FROM case_scopes WHERE case_id=?",(cid,))
 sm={x["scope_id"]:x for x in scopes}; ads={x["ad_id"]:x for x in query("ads.sqlite","SELECT * FROM ads")}
 ds=[]
 for s in scopes:
  if s["eligible"]: ds+=query("delivery_report.sqlite","SELECT * FROM delivery_report WHERE scope_id=? AND delivery_date<=?",(s["scope_id"],cutoff))
 groups=defaultdict(list)
 for d in ds: groups[(d["ad_id"],d["scope_id"])].append(d)
 candidates=[]; metrics=[]; refs=[]
 for (ad,scope),items in groups.items():
  spend=sum(float(d["spend_usd"]) for d in items); outcomes=0; outok=True; sn=sd=0; secok=True; secstate="confirmed"; evidence=[]
  for d in items:
   rr=query("outcome_reports.sqlite","SELECT * FROM outcome_reports WHERE delivery_id=? AND event=? AND stage='outcome' AND reported_on<=? ORDER BY reported_on",(d["delivery_id"],c["success_event"],cutoff))
   rr=[r for r in rr if not r["settles_on"] or r["settles_on"]<=cutoff]
   if rr and rr[-1]["count"] is not None: outcomes+=int(rr[-1]["count"]); evidence.append(rr[-1]["report_id"])
   else: outok=False
   sr=query("secondary_reports.sqlite","SELECT * FROM secondary_reports WHERE delivery_id=? AND metric=? AND reported_on<=? ORDER BY reported_on",(d["delivery_id"],c["secondary_metric"],cutoff))
   r=sr[-1] if sr else None
   if not r or r["numerator"] is None or not r["denominator"] or (r["settles_on"] and r["settles_on"]>cutoff): secok=False; secstate="pending" if r else "unavailable"
   else: sn+=int(r["numerator"]); sd+=int(r["denominator"]); evidence.append(r["report_id"])
  if not outok: outcomes=None
  sec=100*sn/sd if secok and sd else None; op=c.get("secondary_operator") or "<="; lim=c.get("secondary_limit_pct")
  passed=None if sec is None or lim in (None,"") else (sec<=float(lim) if op=="<=" else sec>=float(lim) if op==">=" else None)
  s=sm[scope]; al=query("ad_limits.sqlite","SELECT * FROM ad_limits WHERE scope_id=? AND ad_id=? AND effective_on<=? AND reported_on<=? ORDER BY reported_on",(scope,ad,cutoff))
  caps=[float(s["max_spend_usd"])] if s["max_spend_usd"] is not None else [float(c["budget_usd"])]
  if al:
   a=al[-1]
   if a["max_spend_usd"] is not None: caps.append(float(a["max_spend_usd"]))
   if a["remaining_capacity"] is not None: caps.append(float(a["remaining_capacity"]))
  cap=max(0,min(caps)); cpo=spend/outcomes if outcomes else None
  val=float(c.get("outcome_value_usd") or 0); net=outcomes*val-spend if outcomes is not None else None
  objective=c["objective"]
  score=(outcomes or 0) if objective=="max_confirmed_outcomes" else (net/spend if net is not None and spend else -1e9) if objective=="net_value" else -(cpo if cpo is not None else 1e9)
  eligible=bool(s["eligible"]) and passed is True and outcomes is not None and outcomes>0
  candidates.append(dict(ad=ad,scope=scope,cap=cap,eligible=eligible,score=score))
  pv=cpo if objective=="cost_per_outcome" else net if objective=="net_value" else outcomes
  metrics.append({"ad_variant_id":ad,"scope":{"scope_id":scope},"spend_usd":round(spend,2),"qualifying_outcomes":outcomes,
   "primary":{"name":objective,"value":round(pv,2) if pv is not None else None,"unit":"USD" if objective!="max_confirmed_outcomes" else "count","status":"confirmed" if outcomes is not None else "unavailable"},
   "secondary":{"name":c["secondary_metric"],"value":round(sec,2) if sec is not None else None,"unit":"percent","status":"confirmed" if sec is not None else secstate,"operator":op,"limit":float(lim) if lim not in (None,"") else None,"meets_limit":passed}})
  refs.append({"source_id":scope,"detail":"Scope eligibility and spend cap"})
  refs += [{"source_id":x,"detail":"Outcome or secondary report used for this placement"} for x in evidence]
  refs += [{"source_id":d["delivery_id"],"detail":"Delivery and spend record"} for d in items]
  if al: refs.append({"source_id":al[-1]["limit_id"],"detail":al[-1]["reason"]})
 budget=float(c["budget_usd"]); allocations=[]
 for x in sorted((x for x in candidates if x["eligible"]),key=lambda x:(-x["score"],x["ad"],x["scope"])):
  amount=min(budget,x["cap"])
  if amount>0: allocations.append({"ad_variant_id":x["ad"],"scope":{"scope_id":x["scope"]},"allocation_usd":round(amount,2)}); budget=round(budget-amount,2)
 creative=[]
 if allocations:
  chosen=allocations[0]["ad_variant_id"]; ad=ads.get(chosen,{})
  if ad.get("ad_copy") or ad.get("cta"): creative=[{"ad_variant_id":chosen,"element":"ad copy and CTA","proposed_change":"Retain the currently evidenced message and CTA; do not infer unisolated creative causality.","reference":(ad.get("ad_copy") or "")[:200],"reason":"Selected placement passes the observed outcome and secondary-metric checks.","source_id":chosen}]
 return {"case_id":cid,"allocations_json":dump(allocations),"unallocated_budget_usd":f"{max(0,budget):.2f}","decision_metrics_json":dump(metrics),"creative_recommendations_json":dump(creative),"comparisons_json":"[]","evidence_refs_json":dump(refs),"rationale":f"Evaluated placements using evidence available by {cutoff}. Funded only placements with confirmed outcomes and a confirmed passing secondary limit; unsupported budget remains unallocated."}
def run(inp=None,out=None):
 src=Path(inp) if inp else DATA/"marketing_requests.csv"; dst=Path(out) if out else ROOT/"output.csv"
 with src.open(encoding="utf-8-sig",newline="") as f: cases=list(csv.DictReader(f))
 with dst.open("w",encoding="utf-8",newline="") as f:
  w=csv.DictWriter(f,fieldnames=FIELDS,lineterminator="\n"); w.writeheader()
  for c in cases: w.writerow(plan(c))
 print("Wrote "+str(len(cases))+" plans to "+str(dst))
if __name__=="__main__":
 p=argparse.ArgumentParser(); p.add_argument("--input"); p.add_argument("--output"); a=p.parse_args(); run(a.input,a.output)
