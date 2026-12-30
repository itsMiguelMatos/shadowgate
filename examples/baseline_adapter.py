import json,sys,time
for line in sys.stdin:
    if not line.strip():continue
    r=json.loads(line)
    start=time.perf_counter_ns()
    body={"total_cents":r["quantity"]*r["unit_cents"],"currency":"BRL"}
    duration=(time.perf_counter_ns()-start)/1e6
    print(json.dumps({"id":r["id"],"route":r["route"],"status":200,"latency_ms":duration,"body":body}))
