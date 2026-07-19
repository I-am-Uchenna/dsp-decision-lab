# Methodology

## Research question

Can a non-anticipating, constraint-aware controller satisfy delivery, early-spend, and CPC gates while preserving clicks on item-group-disjoint BAT first-price-auction replays?

## Design

- Unit of independence: `item_id`, which may own several campaigns; never an auction row.
- Split: deterministic BLAKE2b hash of (`item_id`, seed) into 60% train, 20% validation, 20% test. The reference split contains 2,553/841/848 items and 5,974/2,212/2,110 campaigns.
- Model selection: finite policy grids on validation campaigns only.
- Feasibility selection: utilization >= 0.90, quick-spend rate <= 0.10, and mean CPC-violation rate <= 0.10. Among feasible candidates, clicks break ties; if none is feasible, normalized constraint violation is minimized before clicks.
- Final report: frozen test campaigns only.
- Uncertainty: 95% non-parametric bootstrap intervals over item clusters with 5,000 resamples. Paired challenger-baseline tests share clusters and use Holm family-wise error correction.
- Pacing: campaign-normalized hour-of-week `AuctionCount` profiles are learned from training campaigns. Region profiles are retained only with sufficient support and shrink toward the global prior; the prior is frozen before validation/test.
- Safety: bids are non-negative and realized spend is clipped to remaining budget exactly as in the BAT simulator. Bid movement is rate-limited in price-bin space; bids are not capped to remaining balance because that would make valid FPA price bins unreachable.
- Objective: each campaign has an explicit target CPC. The reference value of 100 is a transparent benchmark proxy. `profit_proxy = clicks * target_cpc - spend`; neither quantity is claimed to be true advertiser value.

## Policies

1. **Fixed fraction**: static bid proportional to initial campaign budget.
2. **BAT adaptive linear**: the benchmark's adaptive-linear pacing structure, with a cold start and bounded price-bin corrections.
3. **Traffic-aware PID**: proportional, integral, and derivative delivery control against the frozen traffic plan.
4. **Constraint-safe**: PID delivery control plus an online CPC Lagrange multiplier, a Beta-posterior uncertainty penalty, urgency correction, and support-aware movement.
5. **Two-stage guarded**: adaptive-linear exploration early, then guarded catch-up late with explicit CPC-bin suppression. Its switch point and guard strength are tuned on validation only.
6. **Hindsight static**: chooses one static bid using the campaign's full future curve. It is a future-aware diagnostic, excluded from model selection and deployment.

Constraint-safe ablations remove the CPC dual, posterior-risk term, or urgency term one at a time. These isolate mechanism effects without turning ablations into deployment candidates.

The constraint-safe controller is an experimental synthesis, not a claim of a new peer-reviewed state of the art.

## Metrics

Clicks, spend, CPC, budget utilization, goal attainment, profit/ROAS proxies, absolute delivery error, pacing RMSE, quick-spend rate, CPC violation, historical-support violation, and policy-decision p95 latency are computed for every campaign. Results are also sliced by budget, duration, region, and category. The experiment manifest records all validation candidates, gates, chosen parameters, split members, priors, environment, and frozen configuration.

## Causal boundary

At hour *t*, each deployable policy receives only campaign metadata, a frozen traffic plan, remaining budget, and outcomes observed through *t-1*. Auction response curves at *t* belong to the simulator environment and are never exposed to the policy. The hindsight-static diagnostic is visibly segregated because it violates this information boundary. No conclusion is framed as causal production lift; that requires online randomization.
