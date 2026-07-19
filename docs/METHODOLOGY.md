# Methodology

## Research question

Can a causal, constraint-aware controller improve the click/delivery trade-off over fixed, linear, and traffic-aware PID bidding on campaign-disjoint BAT first-price-auction replays?

## Design

- Unit of independence: campaign, never auction row.
- Split: deterministic BLAKE2b hash into 60% train, 20% validation, 20% test.
- Model selection: finite policy grids on validation campaigns only.
- Final report: frozen test campaigns only.
- Uncertainty: 95% non-parametric bootstrap intervals over campaigns.
- Pacing: an hour-of-week traffic prior estimated from `AuctionCount` on training campaigns only, then frozen and normalized within each validation or test campaign.
- Safety: bids are non-negative and realized spend is clipped to remaining budget exactly as in the BAT simulator. Bid movement is rate-limited in price-bin space; bids are not capped to remaining balance because that would make valid FPA price bins unreachable.

## Policies

1. **Fixed fraction**: static bid proportional to initial campaign budget.
2. **Adaptive linear**: price-bin corrections based on cumulative delivery error.
3. **Traffic-aware PID**: proportional, integral, and derivative delivery control.
4. **Constraint-safe**: PID delivery control plus an online CPC Lagrange multiplier and a Beta-posterior uncertainty penalty.

The constraint-safe controller is an experimental synthesis, not a claim of a new peer-reviewed state of the art.

## Metrics

Clicks, spend, CPC, budget utilization, absolute delivery error, pacing RMSE, quick-spend rate, historical-support violation rate, and policy decision p95 latency are computed for every campaign. The tuning utility is explicitly recorded in the experiment manifest and is not substituted for the operational metrics. Final comparisons use paired campaign-level bootstrap deltas in addition to marginal confidence intervals.

## Causal boundary

At hour *t*, each attainable policy receives only campaign metadata, a frozen traffic plan, remaining budget, and outcomes observed through *t-1*. Auction response curves at *t* belong to the simulator environment and are never exposed to the policy. No conclusion is framed as a causal production lift; that requires online randomization.
