# Shadowgate

**A successful deployment is not evidence that the new API behaves correctly.**

Shadowgate compares paired baseline and candidate response captures offline. Its release gate checks semantic payload drift, status changes, request pairing, paired latency and the uncertainty of the observed mismatch rate. It never sends a request to a production system.

![Passing and blocked release evidence](docs/evidence.svg)

[Passing report](docs/passing.html) · [Blocked report](docs/blocked.html) · [Raw blocked evidence](docs/blocked.json)

[Engineering code review](docs/code-review.md) · [Regression tests](tests/test_review_regressions.py)

## A failure worth catching

A checkout API is migrated. Both versions receive the same logical requests in a controlled test environment. Request IDs differ between versions by design, but totals and status codes should not.

The included reproducible capture generator produces three datasets for 500 identical logical requests. One candidate changes only generated request IDs and adds 3 ms per request. The broken candidate changes prices on 46 responses, returns 23 different status codes and adds 45 ms.

| Gate | Safe candidate | Broken candidate |
| :--- | ---: | ---: |
| Paired requests | 500 | 500 |
| Semantic/status/route mismatches | 0 | 46 |
| HTTP status changes | 0 | 23 |
| Wilson upper bound | 0.76% | 12.05% |
| Paired p95 latency difference | +3 ms | +45 ms |
| Decision | PASS | BLOCK |

This is injected regression evidence, not a claim about a real checkout deployment.

## Run the release check

Python 3.10+, no third-party libraries.

```sh
python shadowgate.py --demo safe --output safe.json
python shadowgate.py --demo broken --output broken.json
python -m unittest discover -s tests -v
```

The broken demo intentionally exits with status 1. Open each generated HTML report to inspect the reason.

```sh
python shadowgate.py baseline.jsonl candidate.jsonl --policy examples/policy.json
```

A capture line includes a shared logical request ID, a stable route, status, measured elapsed milliseconds and the parsed JSON body.

```json
{"id":"case-17","route":"/checkout/quote","status":200,"latency_ms":62,"body":{"total_cents":1299,"currency":"BRL","request_id":"a19"}}
```

Pairing is by exact ID rather than file order. Captures should originate in a controlled replay environment with sanitized data.

## Run a real local differential replay

The optional subprocess harness starts two trusted Python adapters, feeds each the same JSONL request fixture, checks that both return the full expected set of request IDs and routes, and runs the release gate.

```sh
python replay.py examples/requests.jsonl examples/baseline_adapter.py \
  examples/candidate_adapter.py --policy examples/policy.json
```

The example executes two implementations of a checkout calculation. An intentional integer-amount defect changes totals for even quantities. It returns BLOCK. The harness sets a timeout, requires valid captures and never runs a shell command. The selected scripts are ordinary programs with your local permissions; only run adapters you trust. Their reported timings cover the local operation, not network or subprocess overhead.

## Policy

```json
{
  "ignore_paths": ["/request_id"],
  "max_mismatch_rate": 0.02,
  "min_samples": 200,
  "max_p95_delta_ms": 20
}
```

Only explicitly listed RFC 6901-style JSON pointer paths are ignored. Other paths use strict structural comparison: arrays are ordered, booleans are not numbers, and missing fields are meaningful. The report lists changed paths without printing response values.

```mermaid
flowchart TD
  A[Baseline capture] --> C[Pair by request ID]
  B[Candidate capture] --> C
  C --> D[Structural diff and timing]
  D --> E[Policy and uncertainty]
  E --> F[PASS / HOLD / BLOCK]
```

## Gate decisions

| Exit | Decision | Meaning |
| ---: | :--- | :--- |
| 0 | PASS | All budget and evidence gates satisfied |
| 1 | BLOCK | Unpaired IDs, status or route changes, excessive observed mismatch or latency |
| 2 | HOLD | No hard failure, but the sample size or statistical upper bound is insufficient |

The upper endpoint of the 95% Wilson score interval prevents a small sample with zero mismatches from being treated as strong evidence of safety. With 500 clean pairs the upper bound is approximately 0.76%, below the default 2% budget. With ten clean pairs it is much higher; the release remains on hold.

Latency is the nearest-rank p95 of *paired differences* (candidate minus baseline), not the difference between two independent p95s. It is useful when the same logical requests can be paired.

## Boundaries

Production capture collection and live traffic mirroring are deliberately out of scope: a replay tool must avoid repeating writes, charging cards or leaking production data. Shadowgate can consume captures from a separately controlled harness. Response values are omitted from the report, but IDs, routes and JSON keys still need sanitization.

The Wilson calculation assumes independent representative paired observations; correlated requests or repeated retries may make it overconfident. Thresholds are policies rather than universal deployment guarantees. The current loader is in-memory, and the JSON diff assumes reasonably bounded nesting.

Tests cover pointer escaping, ignored fields, strict types, duplicate JSON keys, missing pairs, small-sample HOLD and a known broken release.

MIT licensed.
