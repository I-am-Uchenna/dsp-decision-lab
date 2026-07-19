# Literature positioning

## BAT: executable benchmark

BAT supplies aggregate bid-response curves, campaign budgets, and first-price-auction replay semantics. It is the only external dataset executed in the v0.2.0 reference result. The adaptive-linear baseline follows the BAT pacing structure, while the new two-stage guarded policy adds a validation-selected transition and explicit CPC protection. The project does not claim an exact reproduction of every model in the BAT paper.

## AuctionNet: market realism extension

AuctionNet adds auction-level generated trajectories and distinguishes GSP from FPA mechanisms. Its primary value here is testing mechanism shift, clearing-price logic, and request-level policies that BAT aggregates cannot represent. The executable adapter deliberately carries the mechanism field so results cannot be silently pooled with BAT.

## MAC/PyMAL: delayed advertiser value extension

MAC addresses multi-touch attribution and delayed conversion value. It can replace the transparent CPC benchmark proxy with estimated impression value, but it does not supply an auction market by itself. A valid combined study must cross-fit the value model, preserve event-time ordering, and report attribution error separately from bidding-policy error.

## Research claim boundary

The v0.2.0 contribution is a rigorous full-BAT decision benchmark and a guarded controller that is jointly feasible under explicit offline gates. It is not a new causal estimator, a live-exchange result, or a state-of-the-art claim across BAT, AuctionNet, and MAC. Those stronger claims require external-dataset execution and randomized production evidence.
