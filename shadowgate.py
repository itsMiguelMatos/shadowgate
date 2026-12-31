"""Replay captured response pairs offline; never sends traffic to production."""
from __future__ import annotations
import argparse,json,math,random,re
from pathlib import Path
from collections import Counter

def strict_object(pairs):
    obj={}
    for k,v in pairs:
        if k in obj:raise ValueError("duplicate JSON key")
        obj[k]=v
    return obj

def reject_constant(v):raise ValueError("nonfinite JSON: "+v)

def finite_float(value):
    number = float(value)
    if not math.isfinite(number):raise ValueError("nonfinite JSON number")
    return number

def load(path):
    rows={}
    with Path(path).open(encoding="utf-8") as source:
        for i,line in enumerate(source,1):
            if not line.strip():continue
            try:
                r=json.loads(line,object_pairs_hook=strict_object,parse_constant=reject_constant,parse_float=finite_float)
                id=r["id"]
                if not isinstance(id,str) or not id or id in rows:raise ValueError("invalid or duplicate id")
                if type(r["status"]) is not int or not 100<=r["status"]<=599:raise ValueError("invalid HTTP status")
                if isinstance(r["latency_ms"],bool) or not math.isfinite(r["latency_ms"]) or r["latency_ms"]<0:raise ValueError("invalid latency")
                if not isinstance(r["route"],str) or not r["route"]:raise ValueError("invalid route")
                r["body"]
                rows[id]=r
            except (KeyError,ValueError,TypeError) as e:raise ValueError(f"{path}:{i}: {e}") from e
    if not rows:raise ValueError("empty capture")
    return rows

def pointer(parent,key):return parent+"/"+str(key).replace("~","~0").replace("/","~1")

def diff(a,b,ignored=frozenset(),path=""):
    """Return changed paths, never response values. Arrays are ordered."""
    if path in ignored:return []
    if type(a)!=type(b):return [path or "/"]
    if isinstance(a,dict):
        result=[]
        for k in sorted(a.keys()|b.keys()):
            p=pointer(path,k)
            if p in ignored:continue
            if k not in a or k not in b:result.append(p)
            else:result.extend(diff(a[k],b[k],ignored,p))
        return result
    if isinstance(a,list):
        if len(a)!=len(b):return [path or "/"]
        return [p for i,(x,y) in enumerate(zip(a,b)) for p in diff(x,y,ignored,pointer(path,i))]
    return [] if a==b else [path or "/"]

def wilson_upper(k,n,z=1.96):
    if not n:return 1.
    p=k/n
    return min(1.,(p+z*z/(2*n)+z*math.sqrt(p*(1-p)/n+z*z/(4*n*n)))/(1+z*z/n))

def p95(v):
    if not v:return None
    return sorted(v)[math.ceil(.95*len(v))-1]

def gate(base,candidate,policy):
    if not isinstance(policy,dict) or set(policy)-{"ignore_paths","max_mismatch_rate","min_samples","max_p95_delta_ms"}:
        raise ValueError("unknown policy fields")
    ignored=policy.get("ignore_paths",[])
    if not isinstance(ignored,list) or any(not isinstance(v,str) for v in ignored):
        raise ValueError("ignore_paths must be a list of strings")
    ignore=frozenset(ignored)
    if any(not isinstance(p,str) or not p.startswith("/") or re.search(r"~(?![01])",p) for p in ignore):raise ValueError("ignore paths must be JSON pointers")
    rate=policy.get("max_mismatch_rate",.02)
    minimum=policy.get("min_samples",200)
    latency_limit=policy.get("max_p95_delta_ms",20)
    if type(rate) not in (int,float) or not 0<rate<1 or type(minimum) is not int or minimum<1 or type(latency_limit) not in (int,float) or not math.isfinite(latency_limit) or latency_limit<0:
        raise ValueError("invalid release policy")
    missing=sorted(base.keys()-candidate.keys())
    extra=sorted(candidate.keys()-base.keys())
    shared=sorted(base.keys()&candidate.keys())
    failures=[]; paths=Counter(); latencies=[]; status_errors=0; routes=Counter()
    for id in shared:
        a,b=base[id],candidate[id]
        changes=diff(a["body"],b["body"],ignore)
        status_changed=a["status"]!=b["status"]
        status_errors+=int(status_changed)
        route_changed=a["route"]!=b["route"]
        latency=b["latency_ms"]-a["latency_ms"]
        latencies.append(latency)
        if changes or status_changed or route_changed:
            failures.append(dict(id=id,route=a["route"],status_changed=status_changed,route_changed=route_changed,paths=changes))
            paths.update(changes)
            routes[a["route"]]+=1
    n=len(shared);k=len(failures)
    upper=wilson_upper(k,n)
    delta=p95(latencies)
    reasons=[]
    if missing or extra:reasons.append("unpaired capture IDs")
    if status_errors:reasons.append("HTTP status regressions")
    if any(f["route_changed"] for f in failures):reasons.append("route identity changed")
    if n and k/n>rate:reasons.append("observed mismatch budget exceeded")
    if delta is not None and delta>latency_limit:reasons.append("paired p95 latency delta exceeded")
    if reasons:decision="BLOCK"
    elif n<minimum or upper>rate:decision="HOLD";reasons.append("insufficient statistical evidence")
    else:decision="PASS"
    return dict(decision=decision,reasons=reasons,paired=n,mismatches=k,upper_95=upper,
                observed_rate=k/n if n else None,paired_p95_delta_ms=delta,status_changes=status_errors,
                missing_ids=missing,extra_ids=extra,path_counts=dict(paths.most_common()),route_counts=dict(routes),
                examples=failures[:25],policy=policy)

def demo(directory):
    rng=random.Random(421)
    d=Path(directory);d.mkdir(parents=True,exist_ok=True)
    policy=dict(ignore_paths=["/request_id"],max_mismatch_rate=.02,min_samples=200,max_p95_delta_ms=20)
    (d/"policy.json").write_text(json.dumps(policy,indent=2)+"\n")
    for name in ("baseline","safe","broken"):
        rng.seed(421)
        with (d/(name+".jsonl")).open("w",encoding="utf-8") as f:
            for i in range(500):
                price=rng.randrange(100,10000)
                latency=rng.randint(45,80)
                bad=name=="broken" and i%11==0
                row=dict(id=f"request-{i:04}",route="/checkout/quote",status=500 if bad and i%22==0 else 200,
                         latency_ms=latency+(45 if name=="broken" else 3 if name=="safe" else 0),
                         body=dict(request_id=f"{name}-{i}",total_cents=price-100 if bad else price,currency="BRL"))
                f.write(json.dumps(row)+"\n")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",nargs="?");p.add_argument("candidate",nargs="?");p.add_argument("--policy")
    p.add_argument("--demo",choices=["safe","broken"]);p.add_argument("--output",default="report.json")
    a=p.parse_args()
    if a.demo:
        demo("examples");a.baseline="examples/baseline.jsonl";a.candidate=f"examples/{a.demo}.jsonl";a.policy="examples/policy.json"
    if not a.baseline or not a.candidate:p.error("provide paired capture files or --demo")
    policy=json.loads(Path(a.policy).read_text(encoding="utf-8"),object_pairs_hook=strict_object,parse_constant=reject_constant,parse_float=finite_float) if a.policy else {}
    r=gate(load(a.baseline),load(a.candidate),policy)
    Path(a.output).write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8")
    from report import render
    render(r,Path(a.output).with_suffix(".html"))
    print(r["decision"]," | ",", ".join(r["reasons"]),f"| {r['mismatches']}/{r['paired']} changed")
    raise SystemExit({"PASS":0,"BLOCK":1,"HOLD":2}[r["decision"]])
if __name__=="__main__":main()
