# BAT/FPA benchmark results

This report is generated from a frozen, campaign-disjoint test split. Hyperparameters are selected on validation campaigns only. Intervals are non-parametric 95% campaign-level bootstrap confidence intervals.

![Benchmark overview](figures/benchmark_overview.png)

## Headline

- Highest mean clicks: **Adaptive linear**.
- Lowest mean budget-delivery error: **Adaptive linear**.
- These are offline replay results on BAT aggregate response curves, not evidence of causal production lift.

## Test metrics

Values are mean [95% CI].

|                   | clicks                  | cpc                     | budget_utilization   | pacing_rmse          | quick_spend          | latency_p95_us          |
|:------------------|:------------------------|:------------------------|:---------------------|:---------------------|:---------------------|:------------------------|
| Adaptive linear   | 17.954 [14.170, 21.638] | 53.758 [43.707, 65.794] | 0.970 [0.957, 0.983] | 0.220 [0.203, 0.237] | 0.070 [0.031, 0.117] | 24.034 [22.499, 26.138] |
| Constraint-safe   | 16.793 [13.754, 20.198] | 54.864 [43.301, 68.102] | 0.931 [0.914, 0.947] | 0.185 [0.171, 0.200] | 0.273 [0.195, 0.359] | 37.751 [34.769, 41.654] |
| Fixed fraction    | 15.552 [12.325, 18.971] | 14.629 [10.958, 19.125] | 0.302 [0.246, 0.362] | 0.451 [0.421, 0.478] | 0.062 [0.023, 0.109] | 1.659 [1.622, 1.696]    |
| Traffic-aware PID | 17.162 [14.038, 20.548] | 56.125 [43.601, 70.746] | 0.949 [0.933, 0.963] | 0.187 [0.174, 0.200] | 0.266 [0.188, 0.344] | 29.679 [27.532, 32.379] |

## Campaign-level trade-off

![Campaign trade-off](figures/campaign_tradeoff.png)

The scatter exposes heterogeneity hidden by aggregate averages. Policy selection for production would require an online randomized experiment, calibrated value signals, exchange-specific auction semantics, and latency/load validation.

## Paired policy deltas

`paired_comparisons.csv` reports constraint-safe minus baseline on the same test campaigns with paired 95% bootstrap intervals. A positive clicks delta favors constraint-safe; negative CPC, delivery-error, and pacing-RMSE deltas favor constraint-safe. An interval spanning zero is not treated as a resolved difference.

| challenger      | baseline          | metric         |   mean_delta |   ci_low |   ci_high |
|:----------------|:------------------|:---------------|-------------:|---------:|----------:|
| constraint_safe | adaptive_linear   | clicks         |      -1.1617 |  -2.5547 |   -0.081  |
| constraint_safe | adaptive_linear   | cpc            |       1.2988 |  -4.5613 |    7.58   |
| constraint_safe | adaptive_linear   | delivery_error |       0.0391 |   0.0195 |    0.0578 |
| constraint_safe | adaptive_linear   | pacing_rmse    |      -0.0345 |  -0.0488 |   -0.0196 |
| constraint_safe | traffic_aware_pid | clicks         |      -0.3696 |  -0.9813 |    0.2642 |
| constraint_safe | traffic_aware_pid | cpc            |      -1.3044 |  -9.1168 |    6.4379 |
| constraint_safe | traffic_aware_pid | delivery_error |       0.0174 |  -0.001  |    0.0368 |
| constraint_safe | traffic_aware_pid | pacing_rmse    |      -0.0015 |  -0.0122 |    0.0098 |

The fixed-fraction policy's low CPC is coupled to only 30.2% mean budget utilization and must not be read as an efficient full-delivery result.

## Selected hyperparameters

```json
{
  "adaptive_linear": {
    "cold_start_fraction": 0.3,
    "gain": 4.0,
    "max_bin_step": 3.0
  },
  "constraint_safe": {
    "cold_start_fraction": 0.3,
    "dual_lr": 0.1,
    "kd": 2.0,
    "ki": 0.4,
    "kp": 11.0,
    "max_bin_step": 4.0,
    "risk_aversion": 0.1,
    "target_cpc": 100.0,
    "urgency_gain": 0.75
  },
  "fixed_fraction": {
    "fraction": 0.35
  },
  "traffic_aware_pid": {
    "cold_start_fraction": 0.3,
    "kd": 1.5,
    "ki": 0.25,
    "kp": 8.0,
    "max_bin_step": 4.0
  }
}
```
