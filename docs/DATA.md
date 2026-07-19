# Data provenance and contracts

## Executable core: BAT/FPA

The benchmark uses the public FPA partition of **BAT: A Benchmark for Auto-bidding in Text Advertising**, released by AvitoTech in 2025. The project downloads data directly from the publisher's Hugging Face dataset and does not redistribute it.

- Dataset: <https://huggingface.co/datasets/AvitoTech/BAT>
- Reference implementation: <https://github.com/avito-tech/bat-autobidding-benchmark>
- Paper: <https://arxiv.org/abs/2505.08485>
- Expected files: `campaigns.csv` (967,021 bytes), `stats.csv` (1,322,967,758 bytes)

`dsp-lab download` resumes partial HTTP transfers, retries transient failures, and rejects files whose byte size or project-pinned known-good SHA-256 digest differs. `dsp-lab prepare` rejects malformed campaigns, malformed response rows, and orphan campaign references before accepting the Parquet conversion. The reference preparation validated 10,296 campaigns and 9,468,695 response rows with zero invalid campaigns, invalid rows, or orphans. Raw and processed data are excluded from Git.

## AuctionNet extension contract

AuctionNet is intentionally optional because its generated trajectories are much larger than BAT. `dsp_decision_lab.adapters.auctionnet` provides configurable column mappings into a canonical auction-event schema and requires an explicit `GSP` or `FPA` mechanism. It validates timestamps, bids, prices, counts, identifiers, and the invariant that winning price cannot exceed bid. Mechanisms must be evaluated separately.

- Project: <https://github.com/alimama-tech/AuctionNet>
- Paper: <https://proceedings.neurips.cc/paper_files/paper/2024/hash/ed1958f7da3b2b346484cbdc7bbf5a54-Abstract-Datasets_and_Benchmarks_Track.html>

## MAC/PyMAL extension contract

MAC supports multi-attribution conversion modelling, not direct substitution for an auction replay. `dsp_decision_lab.adapters.mac` maps impression/request identifiers, conversion time, value, and attribution credit into a canonical delayed-value schema. It validates non-negative values/credits and temporal ordering. Attribution-model error must remain separate from pacing-policy error.

The adapter tests use synthetic fixtures. AuctionNet and MAC are not downloaded or claimed as external-validation results in v0.2.0.

- Dataset: <https://huggingface.co/datasets/alimamaTech/MAC>
- Project: <https://github.com/alimama-tech/PyMAL>

## Governance

No user identifiers are introduced, and no attempt is made to deanonymize records. Dataset terms remain controlling. Before commercial deployment, repeat legal review for consent, regional privacy law, retention, purpose limitation, and exchange contracts.
