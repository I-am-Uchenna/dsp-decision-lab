# Production promotion gates

The included `ShadowDecisionEngine` computes and logs a proposed bid but has no exchange transport. Safety limits fail closed on invalid input, non-finite output, excessive bid, exhausted budget, or policy exceptions.

Promotion should proceed only in this order:

1. **Offline replay:** item-group-disjoint evaluation, registered feasibility gates, subgroup review, and no unsupported bids.
2. **Historical exchange replay:** real request schema, clearing prices, timeouts, value labels, fraud and supply-path features, and exchange-specific policy constraints.
3. **Shadow service:** zero transmitted bids, production traffic mirroring, drift alarms, privacy review, fault injection, and sustained p99 latency/capacity evidence at expected peak load.
4. **Budget-capped canary:** tiny randomized traffic, independent budget/CPC kill switches, rollback ownership, and predeclared sample size and guardrails.
5. **Randomized experiment:** incremental advertiser value as the primary outcome, with delivery, CPC/CPA, IVT, latency, and subgroup harm as constraints.

The local `dsp-lab load-test` command exercises only policy-decision overhead. It is useful for regression detection but cannot certify an end-to-end service-level objective.
