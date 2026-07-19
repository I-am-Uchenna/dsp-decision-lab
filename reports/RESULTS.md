# BAT/FPA benchmark results

This report uses an item-group-disjoint frozen test split. Hyperparameters are selected on validation groups only. Intervals are 95% item-cluster bootstrap intervals. The run uses 5,974 training, 2,212 validation, and 2,110 test campaigns across 2,553/841/848 item groups.

![Benchmark overview](figures/benchmark_overview.png)

## Headline

- Joint-feasible policy under the aggregate gates, selected on validation and confirmed on test: **Two-stage guarded**.
- Highest mean clicks without enforcing all gates: **BAT adaptive linear**.
- Lowest mean budget-delivery error: **Two-stage guarded**.
- The selected two-stage validation candidate was feasible: **True**.
- `Hindsight static` selects a bid with full future knowledge and is a diagnostic, never a deployment candidate.
- These are offline BAT aggregate-response replays, not causal production lift.

## Frozen-test metrics

Values are mean [95% cluster CI]. `profit_proxy = clicks * campaign_target_cpc - spend`; it is transparent but not a replacement for advertiser conversion value.

|                               | clicks                  | cpc                     | budget_utilization   | pacing_rmse          | quick_spend          | profit_proxy                  | latency_p95_us          |
|:------------------------------|:------------------------|:------------------------|:---------------------|:---------------------|:---------------------|:------------------------------|:------------------------|
| BAT adaptive linear           | 25.509 [22.533, 28.836] | 40.083 [35.852, 44.561] | 0.840 [0.821, 0.857] | 0.232 [0.218, 0.245] | 0.016 [0.008, 0.025] | 1999.904 [1706.934, 2327.462] | 11.918 [11.618, 12.244] |
| Constraint-safe               | 18.486 [16.628, 20.528] | 58.377 [52.630, 64.442] | 0.938 [0.931, 0.944] | 0.188 [0.182, 0.195] | 0.308 [0.275, 0.341] | 1294.742 [1122.413, 1487.540] | 20.570 [20.087, 21.080] |
| Fixed fraction                | 18.404 [16.423, 20.617] | 21.739 [17.140, 27.202] | 0.335 [0.300, 0.372] | 0.447 [0.431, 0.461] | 0.098 [0.073, 0.125] | 1518.810 [1334.222, 1723.289] | 0.876 [0.860, 0.892]    |
| Traffic-aware PID             | 19.306 [17.284, 21.519] | 57.770 [51.901, 64.277] | 0.951 [0.944, 0.957] | 0.191 [0.185, 0.196] | 0.271 [0.241, 0.303] | 1350.194 [1154.925, 1559.703] | 15.861 [15.465, 16.275] |
| Two-stage guarded             | 24.445 [21.561, 27.691] | 48.188 [43.714, 53.000] | 0.973 [0.967, 0.979] | 0.202 [0.191, 0.213] | 0.016 [0.008, 0.025] | 1869.368 [1590.356, 2176.702] | 18.805 [18.397, 19.227] |
| Hindsight static (diagnostic) | 23.239 [20.484, 26.173] | 32.393 [29.910, 35.003] | 0.783 [0.766, 0.800] | 0.202 [0.195, 0.210] | 0.000 [0.000, 0.000] | 1897.998 [1639.594, 2179.882] | 0.653 [0.643, 0.662]    |

## Campaign-level trade-off

![Campaign trade-off](figures/campaign_tradeoff.png)

## Paired guarded-policy comparisons

Rows report challenger minus baseline on identical campaigns. Positive clicks/profit favors the challenger; negative CPC, delivery error, and pacing RMSE favors the challenger. `p_value` uses a campaign-weighted cluster-robust normal approximation; `p_holm` adjusts the comparison family using Holm's procedure.

| challenger        | baseline          | metric         |   mean_delta |    ci_low |   ci_high | p_value   | p_holm   |
|:------------------|:------------------|:---------------|-------------:|----------:|----------:|:----------|:---------|
| constraint_safe   | adaptive_linear   | clicks         |      -7.0226 |   -8.9167 |   -5.4935 | <0.0001   | <0.0001  |
| constraint_safe   | adaptive_linear   | cpc            |      18.2937 |   15.5352 |   21.4174 | <0.0001   | <0.0001  |
| constraint_safe   | adaptive_linear   | delivery_error |      -0.098  |   -0.118  |   -0.0798 | <0.0001   | <0.0001  |
| constraint_safe   | adaptive_linear   | pacing_rmse    |      -0.0432 |   -0.0536 |   -0.0327 | <0.0001   | <0.0001  |
| constraint_safe   | adaptive_linear   | profit_proxy   |    -705.162  | -890.028  | -559.52   | <0.0001   | <0.0001  |
| constraint_safe   | traffic_aware_pid | clicks         |      -0.8195 |   -1.1742 |   -0.4815 | <0.0001   | <0.0001  |
| constraint_safe   | traffic_aware_pid | cpc            |       0.6067 |   -1.0976 |    2.1592 | 0.4515    | 0.4515   |
| constraint_safe   | traffic_aware_pid | delivery_error |       0.0129 |    0.0072 |    0.0182 | <0.0001   | <0.0001  |
| constraint_safe   | traffic_aware_pid | pacing_rmse    |      -0.0023 |   -0.0051 |    0.0006 | 0.1158    | 0.2317   |
| constraint_safe   | traffic_aware_pid | profit_proxy   |     -55.4523 |  -95.1573 |  -18.9527 | 0.0047    | 0.0141   |
| two_stage_guarded | adaptive_linear   | clicks         |      -1.0637 |   -1.3329 |   -0.8357 | <0.0001   | <0.0001  |
| two_stage_guarded | adaptive_linear   | cpc            |       8.1048 |    6.2486 |   10.3823 | <0.0001   | <0.0001  |
| two_stage_guarded | adaptive_linear   | delivery_error |      -0.1336 |   -0.1529 |   -0.1161 | <0.0001   | <0.0001  |
| two_stage_guarded | adaptive_linear   | pacing_rmse    |      -0.0298 |   -0.0343 |   -0.0255 | <0.0001   | <0.0001  |
| two_stage_guarded | adaptive_linear   | profit_proxy   |    -130.536  | -157.927  | -106.349  | <0.0001   | <0.0001  |
| two_stage_guarded | traffic_aware_pid | clicks         |       5.1394 |    3.8598 |    6.7924 | <0.0001   | <0.0001  |
| two_stage_guarded | traffic_aware_pid | cpc            |      -9.5822 |  -12.5375 |   -7.1175 | <0.0001   | <0.0001  |
| two_stage_guarded | traffic_aware_pid | delivery_error |      -0.0226 |   -0.0316 |   -0.0138 | <0.0001   | <0.0001  |
| two_stage_guarded | traffic_aware_pid | pacing_rmse    |       0.0111 |    0.0043 |    0.0181 | 0.0015    | 0.0061   |
| two_stage_guarded | traffic_aware_pid | profit_proxy   |     519.175  |  390.059  |  684.894  | <0.0001   | <0.0001  |

The fixed-fraction policy's CPC must be interpreted with its 33.5% mean budget utilization; underdelivery is not efficiency.

## Controller ablations

|                             |   budget_utilization |   clicks |   profit_proxy |   quick_spend |
|:----------------------------|---------------------:|---------:|---------------:|--------------:|
| Constraint-safe: no dual    |                0.945 |   18.553 |        1272.58 |         0.312 |
| Constraint-safe: no risk    |                0.938 |   18.47  |        1292.84 |         0.311 |
| Constraint-safe: no urgency |                0.929 |   18.489 |        1307.38 |         0.294 |
| Constraint-safe             |                0.938 |   18.486 |        1294.74 |         0.308 |

## Guarded-policy subgroup stress test

For each dimension, this table shows the worst gate miss among two-stage-guarded segments with at least 30 campaigns. `worst_normalized_gate_miss = 0` means all three aggregate thresholds are also met in that segment. These are diagnostic slices without multiplicity-adjusted inference; they are not evidence of subgroup safety.

| dimension        | segment           |   campaigns |   clicks |   budget_utilization |   cpc_violation |   quick_spend |   worst_normalized_gate_miss |
|:-----------------|:------------------|------------:|---------:|---------------------:|----------------:|--------------:|-----------------------------:|
| budget_band      | (668.16, 15465.6] |         526 |   45.485 |                0.936 |           0.177 |         0.032 |                        0.774 |
| duration_band    | (73.0, 337.0]     |         164 |  111.159 |                0.968 |           0.162 |         0.006 |                        0.619 |
| logical_category | 3.3               |          36 |    4.841 |                0.874 |           0.369 |         0.028 |                        2.691 |
| region_id        | 650130            |          35 |   21.045 |                0.941 |           0.234 |         0.143 |                        1.339 |

## Selected hyperparameters

```json
{
  "adaptive_linear": {
    "cold_start_fraction": 0.3,
    "factor": 1.5,
    "max_bin_step": 5.0
  },
  "constraint_no_dual": {
    "cold_start_fraction": 0.3,
    "dual_lr": 0.0,
    "kd": 2.0,
    "ki": 0.4,
    "kp": 11.0,
    "max_bin_step": 4.0,
    "risk_aversion": 0.1,
    "urgency_gain": 0.75
  },
  "constraint_no_risk": {
    "cold_start_fraction": 0.3,
    "dual_lr": 0.1,
    "kd": 2.0,
    "ki": 0.4,
    "kp": 11.0,
    "max_bin_step": 4.0,
    "risk_aversion": 0.0,
    "urgency_gain": 0.75
  },
  "constraint_no_urgency": {
    "cold_start_fraction": 0.3,
    "dual_lr": 0.1,
    "kd": 2.0,
    "ki": 0.4,
    "kp": 11.0,
    "max_bin_step": 4.0,
    "risk_aversion": 0.1,
    "urgency_gain": 0.0
  },
  "constraint_safe": {
    "cold_start_fraction": 0.3,
    "dual_lr": 0.2,
    "kd": 2.0,
    "ki": 0.4,
    "kp": 11.0,
    "max_bin_step": 4.0,
    "risk_aversion": 0.25,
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
  },
  "two_stage_guarded": {
    "cpc_guard_strength": 16.0,
    "early_factor": 1.5,
    "late_dual_lr": 0.1,
    "late_risk_aversion": 0.1,
    "late_urgency_gain": 1.25,
    "switch_fraction": 0.72
  }
}
```

Subgroup results by budget, duration, region, and category are available in `subgroup_metrics.csv`. Policy selection for production still requires exchange-specific shadow deployment, calibrated conversion value, randomized testing, privacy enforcement, and p99 load validation.
