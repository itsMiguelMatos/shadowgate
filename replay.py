"""Execute two explicitly selected local Python adapters on identical request fixtures.

Adapters are trusted local Python programs with a JSONL stdin/stdout contract.
They must not call production, mutate shared state, or emit private values.
"""
import argparse, json, subprocess, sys, tempfile
from pathlib import Path
from shadowgate import load, gate

def run_adapter(script,requests,output,timeout):
    script=Path(script).resolve()
    if not script.is_file() or script.suffix!=".py":
        raise ValueError("adapter must be an existing Python file")
    with Path(requests).open("rb") as source, Path(output).open("wb") as destination:
        try:
            subprocess.run([sys.executable,str(script)],stdin=source,stdout=destination,
                           stderr=subprocess.PIPE,check=True,timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("adapter timed out") from exc
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"adapter failed with exit code {exc.returncode}") from exc
    return load(output)

def replay(requests,baseline,candidate,policy,timeout=30):
    if timeout<=0:raise ValueError("timeout must be positive")
    with tempfile.TemporaryDirectory() as d:
        a=run_adapter(baseline,requests,Path(d)/"baseline.jsonl",timeout)
        b=run_adapter(candidate,requests,Path(d)/"candidate.jsonl",timeout)
        result=gate(a,b,policy)
        expected={}
        for line in Path(requests).read_text(encoding="utf-8").splitlines():
            if not line.strip():continue
            request=json.loads(line)
            id=request["id"]
            if not isinstance(id,str) or not id or id in expected or not isinstance(request["route"],str):
                raise ValueError("invalid or duplicate request fixture identity")
            expected[id]=request["route"]
        if not expected:raise ValueError("empty request fixture")
        for name,capture in (("baseline",a),("candidate",b)):
            if set(capture)!=set(expected) or any(expected.get(id)!=row["route"] for id,row in capture.items()):
                result["decision"]="BLOCK"
                result["reasons"].append(f"{name} capture does not match request fixture")
        return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("requests");p.add_argument("baseline");p.add_argument("candidate")
    p.add_argument("--policy",required=True);p.add_argument("--time-limit",type=float,default=30)
    p.add_argument("--output",default="report.json")
    args=p.parse_args()
    policy=json.loads(Path(args.policy).read_text())
    r=replay(args.requests,args.baseline,args.candidate,policy,args.time_limit)
    Path(args.output).write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8")
    from report import render
    render(r,Path(args.output).with_suffix(".html"))
    print(r["decision"],r["reasons"])
    raise SystemExit({"PASS":0,"BLOCK":1,"HOLD":2}[r["decision"]])
if __name__=="__main__":main()
