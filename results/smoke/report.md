# V2X-Guard week-1 results: misbehaviour detection and downstream safety

Deterministic safety baseline for the blind-intersection scenario. No generative model participates in any decision reported here; the investigation agent is a separate, later layer.

## Provenance

- Experiment id: `smoke`
- Scenario: `blind_intersection_v1`
- Software version: `v2xguard-0.1.0`
- Pre-registered design hash: `24bf75595b64c5ff7e12d6454fe6cb05b14aa590ade7faa0243213271ebb1410`
- Manifest frozen at: `2026-08-23T18:24:00+00:00`
- Calibration seeds: `[1000, 1001, 1002]`
- Evaluation seeds (reserved before calibration): `[1003, 1004, 1005, 1006]`
- Evaluation runs: 48


## Calibrated thresholds

Fitted on benign calibration runs only, at a per-component false-positive budget of 0.010 / 3 with a safety factor of 1.25.

| disturbance | eps_road (m) | tau_r (m) | tau_age (ms) | samples (offroad / residual / age) |
| --- | --- | --- | --- | --- |
| nominal | 0.50 | 5.85 | 111 | 492 / 489 / 492 |


### Held-out benign false-positive rate

Measured on benign *evaluation* seeds, which no threshold ever saw. This is the check on whether the calibration budget was actually met.

| detector | disturbance | runs | messages | empirical FPR |
| --- | --- | --- | --- | --- |
| combined | nominal | 4 | 567 | 0.0018 |
| plausibility | nominal | 4 | 567 | 0.0000 |
| trajectory | nominal | 4 | 567 | 0.0018 |


## Message-level classification (disturbance = nominal)

Point estimate with a 95% percentile bootstrap CI over evaluation seeds. `n/a` means the metric was undefined for every run in the cell -- for example, recall on a benign run, or detection latency for an attack that was never detected.

| attack_level | detector_id | precision | recall | f1 | fpr | auroc | detection_latency_ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| replay_medium | combined | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | combined | 1.000 [1.000, 1.000] | 0.954 [0.951, 0.958] | 0.977 [0.975, 0.978] | 0.000 [0.000, 0.000] | 0.978 [0.975, 0.982] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | combined | 1.000 [1.000, 1.000] | 0.179 [0.173, 0.184] | 0.303 [0.295, 0.311] | 0.000 [0.000, 0.000] | 0.584 [0.511, 0.657] | 0.000 [0.000, 0.000] |
| replay_medium | plausibility | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| spoof_lateral_medium | plausibility | 1.000 [1.000, 1.000] | 0.954 [0.951, 0.958] | 0.977 [0.975, 0.978] | 0.000 [0.000, 0.000] | 0.979 [0.976, 0.983] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | plausibility | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.501 [0.500, 0.503] | n/a |
| replay_medium | trajectory | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | trajectory | 1.000 [1.000, 1.000] | 0.167 [0.163, 0.170] | 0.286 [0.280, 0.291] | 0.000 [0.000, 0.000] | 0.566 [0.495, 0.641] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | trajectory | 1.000 [1.000, 1.000] | 0.179 [0.173, 0.184] | 0.303 [0.295, 0.311] | 0.000 [0.000, 0.000] | 0.584 [0.511, 0.657] | 0.000 [0.000, 0.000] |


## Downstream driving outcomes (disturbance = nominal)

`collision` and `missed_warning` are rates over runs. `pet_s` is `n/a` when fewer than two vehicles entered the conflict area, and is not imputed.

| attack_level | detector_id | collision | missed_warning | min_ttc_s | pet_s | max_drac_mps2 | min_gap_m | hard_braking_count | ego_clear_time_censored_s | ego_did_not_clear |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| benign | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.161 [2.024, 2.359] | 3.575 [2.700, 5.175] | 3.230 [3.165, 3.294] | 17.865 [15.865, 21.195] | 0.250 [0.000, 0.750] | 14.525 [13.700, 16.100] | 0.000 [0.000, 0.000] |
| replay_medium | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.625 [1.400, 1.850] | 4.495 [4.495, 4.495] | 10.201 [10.070, 10.307] | 1.750 [1.250, 2.000] | 12.800 [12.300, 13.300] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | combined | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| benign | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.161 [2.024, 2.359] | 3.575 [2.700, 5.175] | 3.230 [3.165, 3.294] | 17.865 [15.865, 21.195] | 0.250 [0.000, 0.750] | 14.525 [13.700, 16.100] | 0.000 [0.000, 0.000] |
| replay_medium | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.625 [1.400, 1.850] | 4.495 [4.495, 4.495] | 10.201 [10.070, 10.307] | 1.750 [1.250, 2.000] | 12.800 [12.300, 13.300] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | plausibility | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| benign | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.161 [2.024, 2.359] | 3.575 [2.700, 5.175] | 3.230 [3.165, 3.294] | 17.865 [15.865, 21.195] | 0.250 [0.000, 0.750] | 14.525 [13.700, 16.100] | 0.000 [0.000, 0.000] |
| replay_medium | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.763 [1.740, 1.809] | 2.275 [2.200, 2.350] | 3.761 [3.668, 3.807] | 13.544 [13.339, 13.952] | 0.000 [0.000, 0.000] | 13.300 [13.200, 13.400] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | trajectory | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |


## Paired detector differences (disturbance = nominal)

Differences taken per seed, so scenario variance cancels: for a given seed every detector saw the same scenario, the same attack and the same channel realisation, and only the detector differed. `plausibility` is the baseline, so a value is the first detector's outcome minus the baseline's. A criterion on which no detector pair differed anywhere is stated in a sentence rather than tabulated as a column of zeros.

| criterion | attack | comparison | mean difference [95% CI] |
| --- | --- | --- | --- |
| `max_drac_mps2` | spoof_longitudinal_large | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | spoof_longitudinal_large | combined - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | spoof_lateral_medium | trajectory - plausibility | -0.735 [-0.828, -0.688] |
| `max_drac_mps2` | spoof_lateral_medium | combined - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | replay_medium | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | replay_medium | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_longitudinal_large | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_longitudinal_large | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_lateral_medium | trajectory - plausibility | +3.342 [+3.086, +3.672] |
| `min_gap_m` | spoof_lateral_medium | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | replay_medium | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | replay_medium | combined - plausibility | +0.000 [+0.000, +0.000] |


No detector pair differed on `collision`, `missed_warning`, `ego_did_not_clear` in any condition at this disturbance level: every paired difference was exactly zero, so these criteria cannot separate detectors in this campaign. For collision rate the reason is visible in the data: 0 of 48 evaluation runs ended in a collision, because the fallback policy stopped short every time. The severity of the close calls has to be read from the distance-based criteria instead.


## Does the best classifier drive the safest?

The primary research question, made computable: for each condition, rank detectors by F1 and by a safety outcome, and report where the two rankings disagree. Collision rate is checked alongside four other outcomes, because a policy with an assured-clear-distance fallback can avoid every collision and still drive badly -- a single criterion would tie at zero and report agreement for the wrong reason. Detectors tied for best are all listed, and a disagreement is recorded only when the two tied-for-best sets are disjoint. Each disagreement is then re-tested as a paired per-seed difference between the two winners, so a ranking flip driven by run-to-run noise is visible as such instead of being counted as a finding.

| attack | disturbance | safety criterion | best by F1 | best by criterion | disagree | paired advantage of the safest [95% CI] | beyond noise |
| --- | --- | --- | --- | --- | --- | --- | --- |
| replay_medium | nominal | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_lateral_medium | nominal | `collision` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | nominal | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_lateral_medium | nominal | `missed_warning` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | nominal | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_lateral_medium | nominal | `max_drac_mps2` | combined, plausibility | trajectory | **yes** | -0.735 [-0.828, -0.688] | yes |
| spoof_longitudinal_large | nominal | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_lateral_medium | nominal | `min_gap_m` | combined, plausibility | trajectory | **yes** | +3.342 [+3.086, +3.672] | yes |
| spoof_longitudinal_large | nominal | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_lateral_medium | nominal | `ego_did_not_clear` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | nominal | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |


2 of 15 (condition, criterion) pairs show a disagreement between the best-classifying and the safest detector configuration, affecting 1 of 3 distinct conditions. 2 of those 2 survive a paired per-seed confidence interval that excludes zero; the rest are within run-to-run noise and should not be read as findings.


### Why the rankings disagree

Detectability and severity are not the same axis. A lateral position offset is easy to catch, because it puts the reported position off the carriageway, but it barely changes when the sender will reach the junction -- so a detector that rejects it discards a message whose safety-relevant content was almost correct, and then has nothing to plan against until its own sensors clear the corner. A longitudinal offset is the opposite: it stays on the road and stays kinematically self-consistent, so it survives both checks, and it is the one that falsifies arrival time. The table below puts the best detection any detector achieved beside the worst outcome any detector suffered.

| attack | best F1 (any detector) | worst min gap (m) | worst DRAC (m/s2) | missed-warning rate |
| --- | --- | --- | --- | --- |
| benign | n/a | 15.87 | 3.29 | 0.00 |
| spoof_longitudinal_large | 0.313 | 0.36 | 32.38 | 1.00 |
| spoof_lateral_medium | 0.979 | 9.99 | 4.50 | 0.00 |
| replay_medium | 1.000 | 10.44 | 4.50 | 0.00 |


## Appendix: all disturbance levels

### Classification

| detector_id | attack_level | disturbance_level | precision | recall | f1 | fpr | auroc | detection_latency_ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| combined | replay_medium | nominal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_medium | nominal | 1.000 [1.000, 1.000] | 0.954 [0.951, 0.958] | 0.977 [0.975, 0.978] | 0.000 [0.000, 0.000] | 0.978 [0.975, 0.982] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_large | nominal | 1.000 [1.000, 1.000] | 0.179 [0.173, 0.184] | 0.303 [0.295, 0.311] | 0.000 [0.000, 0.000] | 0.584 [0.511, 0.657] | 0.000 [0.000, 0.000] |
| plausibility | replay_medium | nominal | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| plausibility | spoof_lateral_medium | nominal | 1.000 [1.000, 1.000] | 0.954 [0.951, 0.958] | 0.977 [0.975, 0.978] | 0.000 [0.000, 0.000] | 0.979 [0.976, 0.983] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_large | nominal | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.501 [0.500, 0.503] | n/a |
| trajectory | replay_medium | nominal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_medium | nominal | 1.000 [1.000, 1.000] | 0.167 [0.163, 0.170] | 0.286 [0.280, 0.291] | 0.000 [0.000, 0.000] | 0.566 [0.495, 0.641] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_large | nominal | 1.000 [1.000, 1.000] | 0.179 [0.173, 0.184] | 0.303 [0.295, 0.311] | 0.000 [0.000, 0.000] | 0.584 [0.511, 0.657] | 0.000 [0.000, 0.000] |


### Driving outcomes

| detector_id | attack_level | disturbance_level | collision | missed_warning | min_ttc_s | pet_s | max_drac_mps2 | min_gap_m | hard_braking_count | ego_clear_time_censored_s | ego_did_not_clear |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| combined | benign | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.161 [2.024, 2.359] | 3.575 [2.700, 5.175] | 3.230 [3.165, 3.294] | 17.865 [15.865, 21.195] | 0.250 [0.000, 0.750] | 14.525 [13.700, 16.100] | 0.000 [0.000, 0.000] |
| combined | replay_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.625 [1.400, 1.850] | 4.495 [4.495, 4.495] | 10.201 [10.070, 10.307] | 1.750 [1.250, 2.000] | 12.800 [12.300, 13.300] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_large | nominal | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| plausibility | benign | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.161 [2.024, 2.359] | 3.575 [2.700, 5.175] | 3.230 [3.165, 3.294] | 17.865 [15.865, 21.195] | 0.250 [0.000, 0.750] | 14.525 [13.700, 16.100] | 0.000 [0.000, 0.000] |
| plausibility | replay_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.625 [1.400, 1.850] | 4.495 [4.495, 4.495] | 10.201 [10.070, 10.307] | 1.750 [1.250, 2.000] | 12.800 [12.300, 13.300] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_large | nominal | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| trajectory | benign | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.161 [2.024, 2.359] | 3.575 [2.700, 5.175] | 3.230 [3.165, 3.294] | 17.865 [15.865, 21.195] | 0.250 [0.000, 0.750] | 14.525 [13.700, 16.100] | 0.000 [0.000, 0.000] |
| trajectory | replay_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.763 [1.740, 1.809] | 2.275 [2.200, 2.350] | 3.761 [3.668, 3.807] | 13.544 [13.339, 13.952] | 0.000 [0.000, 0.000] | 13.300 [13.200, 13.400] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_large | nominal | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |


## Limitations

- These are surrogate safety measures in a simulator, not evidence of real-world crash risk, and no universal safety threshold should be inferred from them.
- One intersection, one sender, two attack families. Results describe this scenario, not V2X misbehaviour detection in general.
- Thresholds are calibrated per disturbance level, which is the most favourable case for each detector; calibration mismatch is a separate follow-up ablation.
- The twin is a point-mass kinematic model. Swapping in the SUMO backend changes car-following and lateral dynamics and would require re-calibration.
- Collision counts come from footprint overlap in a two-vehicle scenario, so they measure this specific conflict geometry rather than a general crash rate.
- The fallback policy avoided every collision in this campaign, so collision rate carries no information here and the comparison rests on the distance-based criteria. A scenario with a shorter sight distance or a heavier vehicle would restore the collision signal and should be run before any claim about crash avoidance is made.
