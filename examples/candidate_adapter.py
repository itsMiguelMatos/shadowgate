import json,sys,time
for line in sys.stdin:
    if not line.strip():continue
    r=json.loads(line)
    start=time.perf_counter_ns()
    # Deliberate migration defect: integer amounts are mishandled for even quantities.
    total=r["quantity"]*r["unit_cents"]-(100 if r["quantity"]%2==0 else 0)
    body={"total_cents":total,"currency":"BRL"}
    duration=(time.perf_counter_ns()-start)/1e6
    print(json.dumps({"id":r["id"],"route":r["route"],"status":200,"latency_ms":duration,"body":body}))
