# Data provenance and contracts

## Executable core: BAT/FPA

The benchmark uses the public FPA partition of **BAT: A Benchmark for Auto-bidding in Text Advertising**, released by AvitoTech in 2025. The project downloads data directly from the publisher's Hugging Face dataset and does not redistribute it.

- Dataset: <https://huggingface.co/datasets/AvitoTech/BAT>
- Reference implementation: <https://github.com/avito-tech/bat-autobidding-benchmark>
- Paper: <https://arxiv.org/abs/2505.08485>
- Expected files: `campaigns.csv` (967,021 bytes), `stats.csv` (1,322,967,758 bytes)

`dsp-lab download` records SHA-256 hashes locally. Raw and processed data are excluded from Git.

## AuctionNet extension contract

AuctionNet is intentionally optional because its generated trajectories are much larger than BAT. An adapter must emit the internal step contract: campaign ID, timestamp, bid, clearing/winning cost, impressions, clicks/conversions, budget, and auction mechanism. GSP outcomes must not be mixed with BAT FPA outcomes without a mechanism indicator and separate reporting.

- Project: <https://github.com/alimama-tech/AuctionNet>
- Paper: <https://proceedings.neurips.cc/paper_files/paper/2024/hash/ed1958f7da3b2b346484cbdc7bbf5a54-Abstract-Datasets_and_Benchmarks_Track.html>

## MAC/PyMAL extension contract

MAC supports multi-attribution conversion modelling, not direct substitution for an auction replay. An adapter may produce delayed value estimates keyed by impression/request and feed them into a value-aware bidder. Evaluation must keep attribution-model error separate from pacing-policy error.

- Dataset: <https://huggingface.co/datasets/alimamaTech/MAC>
- Project: <https://github.com/alimama-tech/PyMAL>

## Governance

No user identifiers are introduced, and no attempt is made to deanonymize records. Dataset terms remain controlling. Before commercial deployment, repeat legal review for consent, regional privacy law, retention, purpose limitation, and exchange contracts.
