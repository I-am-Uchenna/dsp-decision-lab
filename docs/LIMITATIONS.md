# Limitations and production gap

- BAT exposes anonymized aggregate surplus curves, not user-level bid requests or a live exchange.
- Historical replay has support limits and cannot estimate counterfactual market response outside logged behavior.
- The public FPA simulator models spend as contacts multiplied by bid; production exchanges may charge on impressions, clicks, conversions, or clearing price under different rules.
- The traffic prior is a global hour-of-week curve learned on training campaigns. Production forecasts should be region/category specific, calibrated on causally available features, and monitored for drift.
- CPC is a proxy constraint. A production DSP needs advertiser value, conversion delay, attribution uncertainty, fraud/IVT controls, frequency caps, privacy enforcement, and supply-path economics.
- Python latency measurements are microbenchmarks, not service-level evidence. A production bidder needs load tests, tail-latency budgets, fault isolation, replay/shadow deployment, and kill switches.
- Offline improvements are hypotheses for online A/B testing, not causal lift claims.
