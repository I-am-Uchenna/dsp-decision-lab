# Limitations and production gap

- BAT exposes anonymized aggregate surplus curves, not user-level bid requests or a live exchange.
- Historical replay has support limits and cannot estimate counterfactual market response outside logged behavior.
- The public FPA simulator models spend as contacts multiplied by bid; production exchanges may charge on impressions, clicks, conversions, or clearing price under different rules.
- The target CPC of 100 and resulting profit/ROAS measures are explicit benchmark proxies, not inferred advertiser economics. Sensitivity can be rerun by changing `experiment.target_cpc`; v0.2.0 publishes only the preregistered 100-unit run.
- The traffic prior uses supported regional shrinkage but no request-level context or drift adaptation. Production forecasts need exchange features, freshness checks, and calibration monitoring.
- AuctionNet and MAC adapters are validated against schema fixtures, but those external datasets are not downloaded or benchmarked in this release.
- The hindsight-static policy has future knowledge and is a diagnostic, not a causal oracle or attainable upper bound.
- Overall feasibility does not imply subgroup safety. The published stress table exposes supported slices that miss at least one gate; production promotion requires separately powered subgroup guardrails.
- CPC control is not conversion-value optimization. A production DSP needs calibrated advertiser value, conversion delay, attribution uncertainty, fraud/IVT controls, frequency caps, privacy enforcement, and supply-path economics.
- Python policy timings and the included shadow load harness are local microbenchmarks, not service-level evidence. No network, serialization, storage, failover, or exchange deadline is simulated.
- Offline improvements are hypotheses for online A/B testing, not causal lift claims.
