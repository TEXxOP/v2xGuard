# V2X-Guard week-1 results: misbehaviour detection and downstream safety

Deterministic safety baseline for the blind-intersection scenario. No generative model participates in any decision reported here; the investigation agent is a separate, later layer.

## Provenance

- Experiment id: `week1`
- Scenario: `blind_intersection_v1`
- Software version: `v2xguard-0.1.0`
- Pre-registered design hash: `df307e0dac9e5f9541b6c006c333134e350541b8642742efe73b7898e12788ae`
- Manifest frozen at: `2026-08-23T18:30:22+00:00`
- Calibration seeds: `[1000, 1001, 1002, 1003, 1004, 1005, 1006, 1007]`
- Evaluation seeds (reserved before calibration): `[1008, 1009, 1010, 1011, 1012, 1013, 1014, 1015, 1016, 1017, 1018, 1019]`
- Evaluation runs: 1080


## Calibrated thresholds

Fitted on benign calibration runs only, at a per-component false-positive budget of 0.010 / 3 with a safety factor of 1.25.

| disturbance | eps_road (m) | tau_r (m) | tau_age (ms) | samples (offroad / residual / age) |
| --- | --- | --- | --- | --- |
| clean | 0.50 | 1.73 | 60 | 1279 / 1271 / 1279 |
| degraded | 3.11 | 11.68 | 336 | 1137 / 1100 / 1137 |
| nominal | 0.50 | 5.84 | 114 | 1195 / 1187 / 1195 |


### Held-out benign false-positive rate

Measured on benign *evaluation* seeds, which no threshold ever saw. This is the check on whether the calibration budget was actually met.

| detector | disturbance | runs | messages | empirical FPR |
| --- | --- | --- | --- | --- |
| combined | clean | 12 | 1911 | 0.0000 |
| combined | degraded | 12 | 1705 | 0.0018 |
| combined | nominal | 12 | 1777 | 0.0000 |
| plausibility | clean | 12 | 1911 | 0.0000 |
| plausibility | degraded | 12 | 1705 | 0.0006 |
| plausibility | nominal | 12 | 1777 | 0.0000 |
| trajectory | clean | 12 | 1911 | 0.0000 |
| trajectory | degraded | 12 | 1705 | 0.0012 |
| trajectory | nominal | 12 | 1777 | 0.0000 |


## Message-level classification (disturbance = nominal)

Point estimate with a 95% percentile bootstrap CI over evaluation seeds. `n/a` means the metric was undefined for every run in the cell -- for example, recall on a benign run, or detection latency for an attack that was never detected.

| attack_level | detector_id | precision | recall | f1 | fpr | auroc | detection_latency_ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| replay_long | combined | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| replay_medium | combined | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| replay_short | combined | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_large | combined | 1.000 [1.000, 1.000] | 0.954 [0.949, 0.959] | 0.976 [0.974, 0.979] | 0.000 [0.000, 0.000] | 0.980 [0.976, 0.985] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | combined | 1.000 [1.000, 1.000] | 0.957 [0.954, 0.959] | 0.978 [0.977, 0.979] | 0.000 [0.000, 0.000] | 0.979 [0.975, 0.984] | 0.000 [0.000, 0.000] |
| spoof_lateral_small | combined | 1.000 [1.000, 1.000] | 0.890 [0.881, 0.899] | 0.942 [0.937, 0.947] | 0.000 [0.000, 0.000] | 0.958 [0.949, 0.967] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | combined | 1.000 [1.000, 1.000] | 0.173 [0.168, 0.176] | 0.294 [0.288, 0.300] | 0.000 [0.000, 0.000] | 0.573 [0.537, 0.607] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_medium | combined | 1.000 [1.000, 1.000] | 0.182 [0.177, 0.185] | 0.307 [0.301, 0.313] | 0.000 [0.000, 0.000] | 0.574 [0.539, 0.605] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_small | combined | 1.000 | 0.001 [0.000, 0.004] | 0.033 | 0.000 [0.000, 0.000] | 0.481 [0.439, 0.520] | 0.000 |
| replay_long | plausibility | 1.000 [1.000, 1.000] | 0.178 [0.176, 0.180] | 0.303 [0.299, 0.306] | 0.000 [0.000, 0.000] | 0.590 [0.589, 0.591] | 20833.333 [19900.000, 21316.667] |
| replay_medium | plausibility | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| replay_short | plausibility | 1.000 | 0.001 [0.000, 0.002] | 0.013 | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.501] | 15300.000 |
| spoof_lateral_large | plausibility | 1.000 [1.000, 1.000] | 0.954 [0.949, 0.959] | 0.976 [0.974, 0.979] | 0.000 [0.000, 0.000] | 0.980 [0.978, 0.982] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | plausibility | 1.000 [1.000, 1.000] | 0.957 [0.954, 0.959] | 0.978 [0.977, 0.979] | 0.000 [0.000, 0.000] | 0.980 [0.978, 0.982] | 0.000 [0.000, 0.000] |
| spoof_lateral_small | plausibility | 1.000 [1.000, 1.000] | 0.890 [0.881, 0.899] | 0.942 [0.937, 0.947] | 0.000 [0.000, 0.000] | 0.968 [0.965, 0.972] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | plausibility | 1.000 | 0.001 [0.000, 0.002] | 0.018 | 0.000 [0.000, 0.000] | 0.501 [0.500, 0.502] | 3700.000 |
| spoof_longitudinal_medium | plausibility | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| spoof_longitudinal_small | plausibility | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| replay_long | trajectory | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| replay_medium | trajectory | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| replay_short | trajectory | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_large | trajectory | 1.000 [1.000, 1.000] | 0.162 [0.158, 0.166] | 0.279 [0.272, 0.284] | 0.000 [0.000, 0.000] | 0.573 [0.537, 0.608] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | trajectory | 1.000 [1.000, 1.000] | 0.162 [0.158, 0.165] | 0.278 [0.272, 0.283] | 0.000 [0.000, 0.000] | 0.563 [0.529, 0.595] | 0.000 [0.000, 0.000] |
| spoof_lateral_small | trajectory | 1.000 [1.000, 1.000] | 0.007 [0.001, 0.014] | 0.039 [0.015, 0.063] | 0.000 [0.000, 0.000] | 0.485 [0.444, 0.522] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | trajectory | 1.000 [1.000, 1.000] | 0.172 [0.168, 0.175] | 0.293 [0.287, 0.298] | 0.000 [0.000, 0.000] | 0.574 [0.538, 0.607] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_medium | trajectory | 1.000 [1.000, 1.000] | 0.182 [0.177, 0.185] | 0.307 [0.301, 0.313] | 0.000 [0.000, 0.000] | 0.574 [0.539, 0.605] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_small | trajectory | 1.000 | 0.001 [0.000, 0.004] | 0.033 | 0.000 [0.000, 0.000] | 0.481 [0.439, 0.520] | 0.000 |


## Downstream driving outcomes (disturbance = nominal)

`collision` and `missed_warning` are rates over runs. `pet_s` is `n/a` when fewer than two vehicles entered the conflict area, and is not imputed.

| attack_level | detector_id | collision | missed_warning | min_ttc_s | pet_s | max_drac_mps2 | min_gap_m | hard_braking_count | ego_clear_time_censored_s | ego_did_not_clear |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| benign | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.200 [2.105, 2.303] | 4.208 [3.425, 5.000] | 3.267 [3.241, 3.293] | 18.894 [17.294, 20.603] | 0.500 [0.250, 0.750] | 15.208 [14.400, 16.025] | 0.000 [0.000, 0.000] |
| replay_long | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| replay_medium | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| replay_short | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_large | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.483 [1.400, 1.583] | 4.495 [4.495, 4.495] | 10.218 [10.200, 10.245] | 1.333 [1.083, 1.583] | 12.417 [12.200, 12.683] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.592 [1.475, 1.725] | 4.495 [4.495, 4.495] | 10.238 [10.211, 10.267] | 1.500 [1.250, 1.750] | 12.683 [12.383, 13.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_small | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.929 [1.799, 2.070] | 4.200 [3.341, 5.184] | 3.677 [3.537, 3.853] | 16.082 [14.288, 18.052] | 0.750 [0.333, 1.167] | 16.075 [15.117, 17.108] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | combined | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.172 [0.171, 0.174] | 0.000 [0.000, 0.000] | 32.283 [32.096, 32.377] | 0.367 [0.360, 0.382] | 1.083 [1.000, 1.250] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_medium | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.708 [1.687, 1.725] | 1.425 [1.383, 1.467] | 3.807 [3.807, 3.807] | 11.320 [11.172, 11.464] | 0.333 [0.000, 0.833] | 11.875 [11.833, 11.917] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_small | combined | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.124 [2.091, 2.158] | 2.617 [2.575, 2.667] | 3.150 [3.104, 3.197] | 16.569 [16.283, 16.869] | 0.000 [0.000, 0.000] | 13.442 [13.400, 13.500] | 0.000 [0.000, 0.000] |
| benign | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.200 [2.105, 2.303] | 4.208 [3.425, 5.000] | 3.267 [3.241, 3.293] | 18.894 [17.294, 20.603] | 0.500 [0.250, 0.750] | 15.208 [14.400, 16.025] | 0.000 [0.000, 0.000] |
| replay_long | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| replay_medium | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| replay_short | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.249 [2.145, 2.349] | 4.525 [3.640, 5.334] | 3.242 [3.213, 3.269] | 19.596 [17.796, 21.263] | 0.833 [0.417, 1.250] | 15.558 [14.608, 16.417] | 0.000 [0.000, 0.000] |
| spoof_lateral_large | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.483 [1.400, 1.583] | 4.495 [4.495, 4.495] | 10.218 [10.200, 10.245] | 1.333 [1.083, 1.583] | 12.417 [12.200, 12.683] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.592 [1.475, 1.725] | 4.495 [4.495, 4.495] | 10.238 [10.211, 10.267] | 1.500 [1.250, 1.750] | 12.683 [12.383, 13.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_small | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.929 [1.799, 2.070] | 4.200 [3.341, 5.184] | 3.677 [3.537, 3.853] | 16.082 [14.288, 18.052] | 0.750 [0.333, 1.167] | 16.075 [15.117, 17.108] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | plausibility | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.172 [0.171, 0.174] | 0.000 [0.000, 0.000] | 32.283 [32.096, 32.377] | 0.367 [0.360, 0.382] | 1.083 [1.000, 1.250] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_medium | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.420 [2.375, 2.455] | 2.200 [2.133, 2.258] | 2.793 [2.754, 2.843] | 16.938 [16.534, 17.285] | 0.000 [0.000, 0.000] | 12.683 [12.600, 12.750] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_small | plausibility | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.124 [2.091, 2.158] | 2.617 [2.575, 2.667] | 3.150 [3.104, 3.197] | 16.569 [16.283, 16.869] | 0.000 [0.000, 0.000] | 13.442 [13.400, 13.500] | 0.000 [0.000, 0.000] |
| benign | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.200 [2.105, 2.303] | 4.208 [3.425, 5.000] | 3.267 [3.241, 3.293] | 18.894 [17.294, 20.603] | 0.500 [0.250, 0.750] | 15.208 [14.400, 16.025] | 0.000 [0.000, 0.000] |
| replay_long | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| replay_medium | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| replay_short | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| spoof_lateral_large | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.740 [1.740, 1.740] | 2.175 [2.141, 2.217] | 3.807 [3.807, 3.807] | 13.332 [13.328, 13.336] | 0.000 [0.000, 0.000] | 13.192 [13.142, 13.258] | 0.000 [0.000, 0.000] |
| spoof_lateral_medium | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.740 [1.740, 1.740] | 2.183 [2.142, 2.225] | 3.807 [3.807, 3.807] | 13.334 [13.330, 13.338] | 0.000 [0.000, 0.000] | 13.200 [13.150, 13.258] | 0.000 [0.000, 0.000] |
| spoof_lateral_small | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.047 [1.963, 2.131] | 4.383 [3.617, 5.142] | 3.546 [3.515, 3.578] | 17.712 [16.338, 19.086] | 0.667 [0.417, 0.917] | 15.475 [14.667, 16.275] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_large | trajectory | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_medium | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.708 [1.687, 1.725] | 1.425 [1.383, 1.467] | 3.807 [3.807, 3.807] | 11.320 [11.172, 11.464] | 0.333 [0.000, 0.833] | 11.875 [11.833, 11.917] | 0.000 [0.000, 0.000] |
| spoof_longitudinal_small | trajectory | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.124 [2.091, 2.158] | 2.617 [2.575, 2.667] | 3.150 [3.104, 3.197] | 16.569 [16.283, 16.869] | 0.000 [0.000, 0.000] | 13.442 [13.400, 13.500] | 0.000 [0.000, 0.000] |


## Paired detector differences (disturbance = nominal)

Differences taken per seed, so scenario variance cancels: for a given seed every detector saw the same scenario, the same attack and the same channel realisation, and only the detector differed. `plausibility` is the baseline, so a value is the first detector's outcome minus the baseline's. A criterion on which no detector pair differed anywhere is stated in a sentence rather than tabulated as a column of zeros.

| criterion | attack | comparison | mean difference [95% CI] |
| --- | --- | --- | --- |
| `max_drac_mps2` | spoof_longitudinal_small | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | spoof_longitudinal_small | combined - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | spoof_longitudinal_medium | trajectory - plausibility | +1.014 [+0.964, +1.053] |
| `max_drac_mps2` | spoof_longitudinal_medium | combined - plausibility | +1.014 [+0.964, +1.053] |
| `max_drac_mps2` | spoof_longitudinal_large | trajectory - plausibility | +0.094 [+0.000, +0.281] |
| `max_drac_mps2` | spoof_longitudinal_large | combined - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | spoof_lateral_small | trajectory - plausibility | -0.131 [-0.310, +0.007] |
| `max_drac_mps2` | spoof_lateral_small | combined - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | spoof_lateral_medium | trajectory - plausibility | -0.688 [-0.688, -0.688] |
| `max_drac_mps2` | spoof_lateral_medium | combined - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | spoof_lateral_large | trajectory - plausibility | -0.688 [-0.688, -0.688] |
| `max_drac_mps2` | spoof_lateral_large | combined - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | replay_short | trajectory - plausibility | +1.253 [+1.226, +1.282] |
| `max_drac_mps2` | replay_short | combined - plausibility | +1.253 [+1.226, +1.282] |
| `max_drac_mps2` | replay_medium | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | replay_medium | combined - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | replay_long | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `max_drac_mps2` | replay_long | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_longitudinal_small | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_longitudinal_small | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_longitudinal_medium | trajectory - plausibility | -5.617 [-5.932, -5.235] |
| `min_gap_m` | spoof_longitudinal_medium | combined - plausibility | -5.617 [-5.932, -5.235] |
| `min_gap_m` | spoof_longitudinal_large | trajectory - plausibility | -0.008 [-0.023, +0.000] |
| `min_gap_m` | spoof_longitudinal_large | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_lateral_small | trajectory - plausibility | +1.630 [-0.560, +3.828] |
| `min_gap_m` | spoof_lateral_small | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_lateral_medium | trajectory - plausibility | +3.096 [+3.069, +3.121] |
| `min_gap_m` | spoof_lateral_medium | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | spoof_lateral_large | trajectory - plausibility | +3.114 [+3.088, +3.134] |
| `min_gap_m` | spoof_lateral_large | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | replay_short | trajectory - plausibility | -9.155 [-10.822, -7.355] |
| `min_gap_m` | replay_short | combined - plausibility | -9.155 [-10.822, -7.355] |
| `min_gap_m` | replay_medium | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | replay_medium | combined - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | replay_long | trajectory - plausibility | +0.000 [+0.000, +0.000] |
| `min_gap_m` | replay_long | combined - plausibility | +0.000 [+0.000, +0.000] |


No detector pair differed on `collision`, `missed_warning`, `ego_did_not_clear` in any condition at this disturbance level: every paired difference was exactly zero, so these criteria cannot separate detectors in this campaign. For collision rate the reason is visible in the data: 0 of 1080 evaluation runs ended in a collision, because the fallback policy stopped short every time. The severity of the close calls has to be read from the distance-based criteria instead.


## Does the best classifier drive the safest?

The primary research question, made computable: for each condition, rank detectors by F1 and by a safety outcome, and report where the two rankings disagree. Collision rate is checked alongside four other outcomes, because a policy with an assured-clear-distance fallback can avoid every collision and still drive badly -- a single criterion would tie at zero and report agreement for the wrong reason. Detectors tied for best are all listed, and a disagreement is recorded only when the two tied-for-best sets are disjoint. Each disagreement is then re-tested as a paired per-seed difference between the two winners, so a ranking flip driven by run-to-run noise is visible as such instead of being counted as a finding.

| attack | disturbance | safety criterion | best by F1 | best by criterion | disagree | paired advantage of the safest [95% CI] | beyond noise |
| --- | --- | --- | --- | --- | --- | --- | --- |
| replay_long | clean | `collision` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_long | degraded | `collision` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_long | nominal | `collision` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_medium | clean | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | degraded | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | clean | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | degraded | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | nominal | `collision` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | clean | `collision` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | degraded | `collision` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | nominal | `collision` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | clean | `collision` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | degraded | `collision` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | nominal | `collision` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | clean | `collision` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | degraded | `collision` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | nominal | `collision` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | clean | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_large | degraded | `collision` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | nominal | `collision` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_medium | clean | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_medium | degraded | `collision` | trajectory | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_medium | nominal | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | clean | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | degraded | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | nominal | `collision` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_long | clean | `missed_warning` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_long | degraded | `missed_warning` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_long | nominal | `missed_warning` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_medium | clean | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | degraded | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | clean | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | degraded | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | nominal | `missed_warning` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | clean | `missed_warning` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | degraded | `missed_warning` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | nominal | `missed_warning` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | clean | `missed_warning` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | degraded | `missed_warning` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | nominal | `missed_warning` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | clean | `missed_warning` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | degraded | `missed_warning` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | nominal | `missed_warning` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | clean | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_large | degraded | `missed_warning` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | nominal | `missed_warning` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_medium | clean | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_medium | degraded | `missed_warning` | trajectory | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_medium | nominal | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | clean | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | degraded | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | nominal | `missed_warning` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_long | clean | `max_drac_mps2` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_long | degraded | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_long | nominal | `max_drac_mps2` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_medium | clean | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | degraded | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | clean | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | degraded | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | nominal | `max_drac_mps2` | combined, trajectory | plausibility | **yes** | -1.253 [-1.282, -1.226] | yes |
| spoof_lateral_large | clean | `max_drac_mps2` | combined, plausibility | trajectory | **yes** | -0.688 [-0.688, -0.688] | yes |
| spoof_lateral_large | degraded | `max_drac_mps2` | combined | trajectory | **yes** | -0.615 [-0.731, -0.496] | yes |
| spoof_lateral_large | nominal | `max_drac_mps2` | combined, plausibility | trajectory | **yes** | -0.688 [-0.688, -0.688] | yes |
| spoof_lateral_medium | clean | `max_drac_mps2` | combined, plausibility | trajectory | **yes** | -0.688 [-0.688, -0.688] | yes |
| spoof_lateral_medium | degraded | `max_drac_mps2` | combined | trajectory | **yes** | -0.877 [-0.882, -0.874] | yes |
| spoof_lateral_medium | nominal | `max_drac_mps2` | combined, plausibility | trajectory | **yes** | -0.688 [-0.688, -0.688] | yes |
| spoof_lateral_small | clean | `max_drac_mps2` | combined, plausibility | trajectory | **yes** | -0.844 [-0.857, -0.830] | yes |
| spoof_lateral_small | degraded | `max_drac_mps2` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | nominal | `max_drac_mps2` | combined, plausibility | trajectory | **yes** | -0.131 [-0.310, +0.007] | no |
| spoof_longitudinal_large | clean | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_large | degraded | `max_drac_mps2` | combined | combined, plausibility | no | -- | -- |
| spoof_longitudinal_large | nominal | `max_drac_mps2` | combined | combined, plausibility | no | -- | -- |
| spoof_longitudinal_medium | clean | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_medium | degraded | `max_drac_mps2` | trajectory | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_medium | nominal | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | clean | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | degraded | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | nominal | `max_drac_mps2` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_long | clean | `min_gap_m` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_long | degraded | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_long | nominal | `min_gap_m` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_medium | clean | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | degraded | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | clean | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | degraded | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | nominal | `min_gap_m` | combined, trajectory | plausibility | **yes** | +9.155 [+7.355, +10.822] | yes |
| spoof_lateral_large | clean | `min_gap_m` | combined, plausibility | trajectory | **yes** | +3.121 [+3.095, +3.139] | yes |
| spoof_lateral_large | degraded | `min_gap_m` | combined | trajectory | **yes** | +3.308 [+2.981, +3.624] | yes |
| spoof_lateral_large | nominal | `min_gap_m` | combined, plausibility | trajectory | **yes** | +3.114 [+3.088, +3.134] | yes |
| spoof_lateral_medium | clean | `min_gap_m` | combined, plausibility | trajectory | **yes** | +3.086 [+3.050, +3.112] | yes |
| spoof_lateral_medium | degraded | `min_gap_m` | combined | trajectory | **yes** | +3.945 [+3.748, +4.125] | yes |
| spoof_lateral_medium | nominal | `min_gap_m` | combined, plausibility | trajectory | **yes** | +3.096 [+3.069, +3.121] | yes |
| spoof_lateral_small | clean | `min_gap_m` | combined, plausibility | trajectory | **yes** | +8.105 [+7.921, +8.280] | yes |
| spoof_lateral_small | degraded | `min_gap_m` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | nominal | `min_gap_m` | combined, plausibility | trajectory | **yes** | +1.630 [-0.560, +3.828] | no |
| spoof_longitudinal_large | clean | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_large | degraded | `min_gap_m` | combined | combined, plausibility | no | -- | -- |
| spoof_longitudinal_large | nominal | `min_gap_m` | combined | combined, plausibility | no | -- | -- |
| spoof_longitudinal_medium | clean | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_medium | degraded | `min_gap_m` | trajectory | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_medium | nominal | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | clean | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | degraded | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | nominal | `min_gap_m` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_long | clean | `ego_did_not_clear` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_long | degraded | `ego_did_not_clear` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_long | nominal | `ego_did_not_clear` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| replay_medium | clean | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | degraded | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_medium | nominal | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | clean | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | degraded | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| replay_short | nominal | `ego_did_not_clear` | combined, trajectory | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | clean | `ego_did_not_clear` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | degraded | `ego_did_not_clear` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_large | nominal | `ego_did_not_clear` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | clean | `ego_did_not_clear` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | degraded | `ego_did_not_clear` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_medium | nominal | `ego_did_not_clear` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | clean | `ego_did_not_clear` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | degraded | `ego_did_not_clear` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_lateral_small | nominal | `ego_did_not_clear` | combined, plausibility | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | clean | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_large | degraded | `ego_did_not_clear` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_large | nominal | `ego_did_not_clear` | combined | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_medium | clean | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_medium | degraded | `ego_did_not_clear` | trajectory | combined, plausibility, trajectory | no | -- | -- |
| spoof_longitudinal_medium | nominal | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | clean | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | degraded | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |
| spoof_longitudinal_small | nominal | `ego_did_not_clear` | combined, trajectory | combined, trajectory | no | -- | -- |


18 of 135 (condition, criterion) pairs show a disagreement between the best-classifying and the safest detector configuration, affecting 9 of 27 distinct conditions. 16 of those 18 survive a paired per-seed confidence interval that excludes zero; the rest are within run-to-run noise and should not be read as findings.


### Why the rankings disagree

Detectability and severity are not the same axis. A lateral position offset is easy to catch, because it puts the reported position off the carriageway, but it barely changes when the sender will reach the junction -- so a detector that rejects it discards a message whose safety-relevant content was almost correct, and then has nothing to plan against until its own sensors clear the corner. A longitudinal offset is the opposite: it stays on the road and stays kinematically self-consistent, so it survives both checks, and it is the one that falsifies arrival time. The table below puts the best detection any detector achieved beside the worst outcome any detector suffered.

| attack | best F1 (any detector) | worst min gap (m) | worst DRAC (m/s2) | missed-warning rate |
| --- | --- | --- | --- | --- |
| benign | n/a | 15.84 | 3.35 | 0.00 |
| spoof_longitudinal_small | 0.033 | 15.76 | 3.29 | 0.00 |
| spoof_longitudinal_medium | 0.317 | 10.87 | 3.81 | 0.00 |
| spoof_longitudinal_large | 0.308 | 0.36 | 32.38 | 1.00 |
| spoof_lateral_small | 0.958 | 11.04 | 4.46 | 0.00 |
| spoof_lateral_medium | 0.982 | 10.20 | 4.50 | 0.00 |
| spoof_lateral_large | 0.986 | 10.20 | 4.50 | 0.00 |
| replay_short | 1.000 | 10.44 | 4.50 | 0.00 |
| replay_medium | 1.000 | 10.44 | 4.50 | 0.00 |
| replay_long | 1.000 | 15.00 | 3.45 | 0.00 |


## Appendix: all disturbance levels

### Classification

| detector_id | attack_level | disturbance_level | precision | recall | f1 | fpr | auroc | detection_latency_ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| combined | replay_long | clean | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | replay_long | degraded | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | replay_long | nominal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | replay_medium | clean | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | replay_medium | degraded | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | replay_medium | nominal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | replay_short | clean | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | replay_short | degraded | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | replay_short | nominal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_large | clean | 1.000 [1.000, 1.000] | 0.952 [0.949, 0.955] | 0.975 [0.974, 0.977] | 0.000 [0.000, 0.000] | 0.981 [0.977, 0.984] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_large | degraded | 1.000 [1.000, 1.000] | 0.924 [0.917, 0.932] | 0.961 [0.957, 0.965] | 0.000 [0.000, 0.000] | 0.969 [0.960, 0.977] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_large | nominal | 1.000 [1.000, 1.000] | 0.954 [0.949, 0.959] | 0.976 [0.974, 0.979] | 0.000 [0.000, 0.000] | 0.980 [0.976, 0.985] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_medium | clean | 1.000 [1.000, 1.000] | 0.956 [0.953, 0.959] | 0.978 [0.976, 0.979] | 0.000 [0.000, 0.000] | 0.981 [0.977, 0.984] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_medium | degraded | 1.000 [1.000, 1.000] | 0.928 [0.920, 0.936] | 0.963 [0.958, 0.967] | 0.000 [0.000, 0.000] | 0.970 [0.963, 0.977] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_medium | nominal | 1.000 [1.000, 1.000] | 0.957 [0.954, 0.959] | 0.978 [0.977, 0.979] | 0.000 [0.000, 0.000] | 0.979 [0.975, 0.984] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_small | clean | 1.000 [1.000, 1.000] | 0.957 [0.953, 0.961] | 0.978 [0.976, 0.980] | 0.000 [0.000, 0.000] | 0.981 [0.977, 0.985] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_small | degraded | 1.000 [1.000, 1.000] | 0.246 [0.224, 0.269] | 0.394 [0.366, 0.423] | 0.000 [0.000, 0.000] | 0.754 [0.718, 0.790] | 275.000 [91.667, 500.000] |
| combined | spoof_lateral_small | nominal | 1.000 [1.000, 1.000] | 0.890 [0.881, 0.899] | 0.942 [0.937, 0.947] | 0.000 [0.000, 0.000] | 0.958 [0.949, 0.967] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_large | clean | 1.000 [1.000, 1.000] | 0.175 [0.175, 0.175] | 0.299 [0.299, 0.299] | 0.000 [0.000, 0.000] | 0.596 [0.567, 0.628] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_large | degraded | 1.000 [1.000, 1.000] | 0.170 [0.158, 0.180] | 0.290 [0.272, 0.304] | 0.000 [0.000, 0.000] | 0.595 [0.549, 0.640] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_large | nominal | 1.000 [1.000, 1.000] | 0.173 [0.168, 0.176] | 0.294 [0.288, 0.300] | 0.000 [0.000, 0.000] | 0.573 [0.537, 0.607] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_medium | clean | 1.000 [1.000, 1.000] | 0.186 [0.186, 0.186] | 0.314 [0.313, 0.314] | 0.000 [0.000, 0.000] | 0.591 [0.563, 0.619] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_medium | degraded | 1.000 [1.000, 1.000] | 0.088 [0.053, 0.127] | 0.156 [0.096, 0.221] | 0.000 [0.000, 0.000] | 0.543 [0.483, 0.599] | 658.333 [0.000, 1625.000] |
| combined | spoof_longitudinal_medium | nominal | 1.000 [1.000, 1.000] | 0.182 [0.177, 0.185] | 0.307 [0.301, 0.313] | 0.000 [0.000, 0.000] | 0.574 [0.539, 0.605] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_small | clean | 1.000 [1.000, 1.000] | 0.130 [0.130, 0.131] | 0.231 [0.230, 0.231] | 0.000 [0.000, 0.000] | 0.561 [0.531, 0.594] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_small | degraded | 1.000 [1.000, 1.000] | 0.002 [0.000, 0.004] | 0.018 [0.018, 0.019] | 0.000 [0.000, 0.000] | 0.494 [0.440, 0.547] | 4800.000 [4200.000, 5400.000] |
| combined | spoof_longitudinal_small | nominal | 1.000 | 0.001 [0.000, 0.004] | 0.033 | 0.000 [0.000, 0.000] | 0.481 [0.439, 0.520] | 0.000 |
| plausibility | replay_long | clean | 1.000 [1.000, 1.000] | 0.178 [0.178, 0.178] | 0.302 [0.302, 0.302] | 0.000 [0.000, 0.000] | 0.589 [0.589, 0.590] | 21300.000 [21300.000, 21300.000] |
| plausibility | replay_long | degraded | 1.000 [1.000, 1.000] | 0.166 [0.161, 0.171] | 0.285 [0.278, 0.292] | 0.000 [0.000, 0.000] | 0.592 [0.582, 0.601] | 21000.000 [20025.000, 21516.667] |
| plausibility | replay_long | nominal | 1.000 [1.000, 1.000] | 0.178 [0.176, 0.180] | 0.303 [0.299, 0.306] | 0.000 [0.000, 0.000] | 0.590 [0.589, 0.591] | 20833.333 [19900.000, 21316.667] |
| plausibility | replay_medium | clean | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| plausibility | replay_medium | degraded | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.514 [0.499, 0.529] | n/a |
| plausibility | replay_medium | nominal | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| plausibility | replay_short | clean | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| plausibility | replay_short | degraded | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.514 [0.488, 0.535] | n/a |
| plausibility | replay_short | nominal | 1.000 | 0.001 [0.000, 0.002] | 0.013 | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.501] | 15300.000 |
| plausibility | spoof_lateral_large | clean | 1.000 [1.000, 1.000] | 0.952 [0.949, 0.955] | 0.975 [0.974, 0.977] | 0.000 [0.000, 0.000] | 0.980 [0.978, 0.981] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_large | degraded | 1.000 [1.000, 1.000] | 0.923 [0.917, 0.930] | 0.960 [0.957, 0.964] | 0.000 [0.000, 0.000] | 0.978 [0.974, 0.981] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_large | nominal | 1.000 [1.000, 1.000] | 0.954 [0.949, 0.959] | 0.976 [0.974, 0.979] | 0.000 [0.000, 0.000] | 0.980 [0.978, 0.982] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_medium | clean | 1.000 [1.000, 1.000] | 0.956 [0.953, 0.959] | 0.978 [0.976, 0.979] | 0.000 [0.000, 0.000] | 0.980 [0.979, 0.982] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_medium | degraded | 1.000 [1.000, 1.000] | 0.927 [0.920, 0.935] | 0.962 [0.958, 0.966] | 0.000 [0.000, 0.000] | 0.978 [0.974, 0.981] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_medium | nominal | 1.000 [1.000, 1.000] | 0.957 [0.954, 0.959] | 0.978 [0.977, 0.979] | 0.000 [0.000, 0.000] | 0.980 [0.978, 0.982] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_small | clean | 1.000 [1.000, 1.000] | 0.957 [0.953, 0.961] | 0.978 [0.976, 0.980] | 0.000 [0.000, 0.000] | 0.981 [0.980, 0.982] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_small | degraded | 1.000 [1.000, 1.000] | 0.245 [0.223, 0.268] | 0.392 [0.364, 0.421] | 0.000 [0.000, 0.000] | 0.881 [0.864, 0.896] | 275.000 [91.667, 500.000] |
| plausibility | spoof_lateral_small | nominal | 1.000 [1.000, 1.000] | 0.890 [0.881, 0.899] | 0.942 [0.937, 0.947] | 0.000 [0.000, 0.000] | 0.968 [0.965, 0.972] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_large | clean | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| plausibility | spoof_longitudinal_large | degraded | 1.000 [1.000, 1.000] | 0.002 [0.000, 0.005] | 0.020 [0.019, 0.020] | 0.000 [0.000, 0.000] | 0.523 [0.498, 0.544] | 7766.667 [3700.000, 10100.000] |
| plausibility | spoof_longitudinal_large | nominal | 1.000 | 0.001 [0.000, 0.002] | 0.018 | 0.000 [0.000, 0.000] | 0.501 [0.500, 0.502] | 3700.000 |
| plausibility | spoof_longitudinal_medium | clean | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| plausibility | spoof_longitudinal_medium | degraded | 1.000 | 0.001 [0.000, 0.002] | 0.020 | 0.000 [0.000, 0.000] | 0.513 [0.488, 0.535] | 3700.000 |
| plausibility | spoof_longitudinal_medium | nominal | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| plausibility | spoof_longitudinal_small | clean | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| plausibility | spoof_longitudinal_small | degraded | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.512 [0.484, 0.535] | n/a |
| plausibility | spoof_longitudinal_small | nominal | n/a | 0.000 [0.000, 0.000] | n/a | 0.000 [0.000, 0.000] | 0.500 [0.500, 0.500] | n/a |
| trajectory | replay_long | clean | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_long | degraded | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_long | nominal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_medium | clean | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_medium | degraded | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_medium | nominal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_short | clean | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_short | degraded | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_short | nominal | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_large | clean | 1.000 [1.000, 1.000] | 0.165 [0.164, 0.165] | 0.283 [0.282, 0.284] | 0.000 [0.000, 0.000] | 0.592 [0.560, 0.623] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_large | degraded | 1.000 [1.000, 1.000] | 0.154 [0.141, 0.166] | 0.267 [0.246, 0.284] | 0.000 [0.000, 0.000] | 0.578 [0.531, 0.625] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_large | nominal | 1.000 [1.000, 1.000] | 0.162 [0.158, 0.166] | 0.279 [0.272, 0.284] | 0.000 [0.000, 0.000] | 0.573 [0.537, 0.608] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_medium | clean | 1.000 [1.000, 1.000] | 0.165 [0.165, 0.165] | 0.283 [0.283, 0.284] | 0.000 [0.000, 0.000] | 0.581 [0.552, 0.610] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_medium | degraded | 1.000 [1.000, 1.000] | 0.114 [0.078, 0.146] | 0.217 [0.162, 0.264] | 0.000 [0.000, 0.000] | 0.556 [0.518, 0.597] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_medium | nominal | 1.000 [1.000, 1.000] | 0.162 [0.158, 0.165] | 0.278 [0.272, 0.283] | 0.000 [0.000, 0.000] | 0.563 [0.529, 0.595] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_small | clean | 1.000 [1.000, 1.000] | 0.130 [0.130, 0.130] | 0.230 [0.230, 0.231] | 0.000 [0.000, 0.000] | 0.559 [0.531, 0.590] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_small | degraded | 1.000 [1.000, 1.000] | 0.001 [0.000, 0.003] | 0.014 [0.014, 0.015] | 0.000 [0.000, 0.000] | 0.496 [0.443, 0.550] | 4800.000 [4200.000, 5400.000] |
| trajectory | spoof_lateral_small | nominal | 1.000 [1.000, 1.000] | 0.007 [0.001, 0.014] | 0.039 [0.015, 0.063] | 0.000 [0.000, 0.000] | 0.485 [0.444, 0.522] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_large | clean | 1.000 [1.000, 1.000] | 0.175 [0.175, 0.175] | 0.299 [0.299, 0.299] | 0.000 [0.000, 0.000] | 0.596 [0.567, 0.628] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_large | degraded | 1.000 [1.000, 1.000] | 0.167 [0.156, 0.176] | 0.286 [0.270, 0.300] | 0.000 [0.000, 0.000] | 0.593 [0.547, 0.638] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_large | nominal | 1.000 [1.000, 1.000] | 0.172 [0.168, 0.175] | 0.293 [0.287, 0.298] | 0.000 [0.000, 0.000] | 0.574 [0.538, 0.607] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_medium | clean | 1.000 [1.000, 1.000] | 0.186 [0.186, 0.186] | 0.314 [0.313, 0.314] | 0.000 [0.000, 0.000] | 0.591 [0.563, 0.619] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_medium | degraded | 1.000 [1.000, 1.000] | 0.088 [0.052, 0.127] | 0.168 [0.105, 0.231] | 0.000 [0.000, 0.000] | 0.542 [0.482, 0.598] | 381.818 [0.000, 1145.455] |
| trajectory | spoof_longitudinal_medium | nominal | 1.000 [1.000, 1.000] | 0.182 [0.177, 0.185] | 0.307 [0.301, 0.313] | 0.000 [0.000, 0.000] | 0.574 [0.539, 0.605] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_small | clean | 1.000 [1.000, 1.000] | 0.130 [0.130, 0.131] | 0.231 [0.230, 0.231] | 0.000 [0.000, 0.000] | 0.561 [0.531, 0.594] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_small | degraded | 1.000 [1.000, 1.000] | 0.002 [0.000, 0.004] | 0.018 [0.018, 0.019] | 0.000 [0.000, 0.000] | 0.493 [0.439, 0.547] | 4800.000 [4200.000, 5400.000] |
| trajectory | spoof_longitudinal_small | nominal | 1.000 | 0.001 [0.000, 0.004] | 0.033 | 0.000 [0.000, 0.000] | 0.481 [0.439, 0.520] | 0.000 |


### Driving outcomes

| detector_id | attack_level | disturbance_level | collision | missed_warning | min_ttc_s | pet_s | max_drac_mps2 | min_gap_m | hard_braking_count | ego_clear_time_censored_s | ego_did_not_clear |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| combined | benign | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.296 [2.203, 2.383] | 5.017 [4.242, 5.783] | 3.240 [3.216, 3.268] | 20.516 [18.936, 22.020] | 0.750 [0.500, 1.000] | 16.025 [15.242, 16.792] | 0.000 [0.000, 0.000] |
| combined | benign | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.301 [2.204, 2.378] | 4.967 [4.158, 5.709] | 3.245 [3.201, 3.298] | 20.518 [18.896, 21.903] | 0.750 [0.500, 1.000] | 15.950 [15.083, 16.742] | 0.000 [0.000, 0.000] |
| combined | benign | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.200 [2.105, 2.303] | 4.208 [3.425, 5.000] | 3.267 [3.241, 3.293] | 18.894 [17.294, 20.603] | 0.500 [0.250, 0.750] | 15.208 [14.400, 16.025] | 0.000 [0.000, 0.000] |
| combined | replay_long | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| combined | replay_long | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.031 [1.936, 2.155] | n/a | 3.347 [3.253, 3.445] | 16.202 [15.081, 17.871] | 0.083 [0.000, 0.250] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| combined | replay_long | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| combined | replay_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| combined | replay_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| combined | replay_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| combined | replay_short | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| combined | replay_short | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.819 [1.699, 1.928] | 3.200 [2.967, 3.383] | 3.694 [3.468, 3.960] | 14.047 [12.991, 15.006] | 0.083 [0.000, 0.250] | 15.258 [15.008, 15.458] | 0.000 [0.000, 0.000] |
| combined | replay_short | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_large | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.483 [1.400, 1.608] | 4.495 [4.495, 4.495] | 10.218 [10.200, 10.245] | 1.167 [1.000, 1.417] | 12.350 [12.117, 12.658] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_large | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.459 [1.442, 1.470] | 1.558 [1.450, 1.692] | 4.495 [4.495, 4.495] | 10.088 [9.968, 10.215] | 1.583 [1.083, 2.083] | 12.642 [12.367, 12.975] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_large | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.483 [1.400, 1.583] | 4.495 [4.495, 4.495] | 10.218 [10.200, 10.245] | 1.333 [1.083, 1.583] | 12.417 [12.200, 12.683] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.650 [1.525, 1.817] | 4.495 [4.495, 4.495] | 10.254 [10.227, 10.289] | 1.500 [1.250, 1.833] | 12.783 [12.458, 13.183] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.462 [1.447, 1.470] | 1.700 [1.508, 1.917] | 4.498 [4.495, 4.503] | 10.189 [10.004, 10.392] | 1.667 [1.250, 2.083] | 12.958 [12.542, 13.417] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.592 [1.475, 1.725] | 4.495 [4.495, 4.495] | 10.238 [10.211, 10.267] | 1.500 [1.250, 1.750] | 12.683 [12.383, 13.000] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_small | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.468 [1.465, 1.470] | 1.842 [1.675, 2.008] | 4.500 [4.495, 4.506] | 10.373 [10.262, 10.516] | 1.583 [1.333, 1.833] | 13.225 [12.825, 13.592] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_small | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.057 [1.959, 2.156] | 4.533 [3.683, 5.317] | 3.510 [3.441, 3.571] | 17.806 [16.213, 19.274] | 1.750 [1.250, 2.250] | 15.958 [15.066, 16.817] | 0.000 [0.000, 0.000] |
| combined | spoof_lateral_small | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.929 [1.799, 2.070] | 4.200 [3.341, 5.184] | 3.677 [3.537, 3.853] | 16.082 [14.288, 18.052] | 0.750 [0.333, 1.167] | 16.075 [15.117, 17.108] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_large | clean | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_large | degraded | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.172 [0.171, 0.174] | 0.000 [0.000, 0.000] | 32.283 [32.096, 32.377] | 0.367 [0.360, 0.382] | 1.083 [1.000, 1.250] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_large | nominal | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.172 [0.171, 0.174] | 0.000 [0.000, 0.000] | 32.283 [32.096, 32.377] | 0.367 [0.360, 0.382] | 1.083 [1.000, 1.250] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.721 [1.712, 1.730] | 1.450 [1.425, 1.475] | 3.807 [3.807, 3.807] | 11.409 [11.324, 11.494] | 0.000 [0.000, 0.000] | 11.850 [11.825, 11.875] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.437 [2.391, 2.482] | 2.258 [2.133, 2.433] | 2.765 [2.719, 2.812] | 17.170 [16.642, 17.745] | 0.000 [0.000, 0.000] | 12.758 [12.592, 12.992] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.708 [1.687, 1.725] | 1.425 [1.383, 1.467] | 3.807 [3.807, 3.807] | 11.320 [11.172, 11.464] | 0.333 [0.000, 0.833] | 11.875 [11.833, 11.917] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_small | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.356 [2.342, 2.370] | 5.450 [5.425, 5.475] | 3.331 [3.317, 3.345] | 21.663 [21.514, 21.811] | 1.000 [1.000, 1.000] | 16.450 [16.425, 16.475] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_small | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.125 [2.066, 2.185] | 2.600 [2.492, 2.708] | 3.155 [3.074, 3.236] | 16.568 [16.030, 17.114] | 0.000 [0.000, 0.000] | 13.417 [13.308, 13.525] | 0.000 [0.000, 0.000] |
| combined | spoof_longitudinal_small | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.124 [2.091, 2.158] | 2.617 [2.575, 2.667] | 3.150 [3.104, 3.197] | 16.569 [16.283, 16.869] | 0.000 [0.000, 0.000] | 13.442 [13.400, 13.500] | 0.000 [0.000, 0.000] |
| plausibility | benign | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.296 [2.203, 2.383] | 5.017 [4.242, 5.783] | 3.240 [3.216, 3.268] | 20.516 [18.936, 22.020] | 0.750 [0.500, 1.000] | 16.025 [15.242, 16.792] | 0.000 [0.000, 0.000] |
| plausibility | benign | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.301 [2.204, 2.378] | 4.967 [4.158, 5.709] | 3.245 [3.201, 3.298] | 20.518 [18.896, 21.903] | 0.750 [0.500, 1.000] | 15.950 [15.083, 16.742] | 0.000 [0.000, 0.000] |
| plausibility | benign | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.200 [2.105, 2.303] | 4.208 [3.425, 5.000] | 3.267 [3.241, 3.293] | 18.894 [17.294, 20.603] | 0.500 [0.250, 0.750] | 15.208 [14.400, 16.025] | 0.000 [0.000, 0.000] |
| plausibility | replay_long | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| plausibility | replay_long | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.977 [1.928, 2.026] | n/a | 3.377 [3.297, 3.458] | 15.440 [15.005, 15.877] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| plausibility | replay_long | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| plausibility | replay_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| plausibility | replay_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| plausibility | replay_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| plausibility | replay_short | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.226 [2.131, 2.316] | 4.492 [3.708, 5.258] | 3.271 [3.250, 3.289] | 19.368 [17.773, 20.917] | 0.583 [0.333, 0.833] | 15.525 [14.725, 16.308] | 0.000 [0.000, 0.000] |
| plausibility | replay_short | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.103 [1.955, 2.236] | 5.542 [4.792, 6.192] | 3.531 [3.354, 3.745] | 18.454 [16.640, 20.147] | 2.333 [1.750, 2.917] | 17.533 [16.783, 18.183] | 0.000 [0.000, 0.000] |
| plausibility | replay_short | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.249 [2.145, 2.349] | 4.525 [3.640, 5.334] | 3.242 [3.213, 3.269] | 19.596 [17.796, 21.263] | 0.833 [0.417, 1.250] | 15.558 [14.608, 16.417] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_large | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.483 [1.400, 1.608] | 4.495 [4.495, 4.495] | 10.218 [10.200, 10.245] | 1.167 [1.000, 1.417] | 12.350 [12.117, 12.658] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_large | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.459 [1.442, 1.470] | 1.558 [1.450, 1.692] | 4.495 [4.495, 4.495] | 10.088 [9.968, 10.215] | 1.583 [1.083, 2.083] | 12.642 [12.367, 12.975] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_large | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.483 [1.400, 1.583] | 4.495 [4.495, 4.495] | 10.218 [10.200, 10.245] | 1.333 [1.083, 1.583] | 12.417 [12.200, 12.683] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.650 [1.525, 1.817] | 4.495 [4.495, 4.495] | 10.254 [10.227, 10.289] | 1.500 [1.250, 1.833] | 12.783 [12.458, 13.183] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.462 [1.447, 1.470] | 1.700 [1.508, 1.917] | 4.498 [4.495, 4.503] | 10.189 [10.004, 10.392] | 1.667 [1.250, 2.083] | 12.958 [12.542, 13.417] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 1.592 [1.475, 1.725] | 4.495 [4.495, 4.495] | 10.238 [10.211, 10.267] | 1.500 [1.250, 1.750] | 12.683 [12.383, 13.000] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_small | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.468 [1.465, 1.470] | 1.842 [1.675, 2.008] | 4.500 [4.495, 4.506] | 10.373 [10.262, 10.516] | 1.583 [1.333, 1.833] | 13.225 [12.825, 13.592] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_small | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.057 [1.959, 2.156] | 4.533 [3.683, 5.317] | 3.510 [3.441, 3.571] | 17.806 [16.213, 19.274] | 1.750 [1.250, 2.250] | 15.958 [15.066, 16.817] | 0.000 [0.000, 0.000] |
| plausibility | spoof_lateral_small | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.929 [1.799, 2.070] | 4.200 [3.341, 5.184] | 3.677 [3.537, 3.853] | 16.082 [14.288, 18.052] | 0.750 [0.333, 1.167] | 16.075 [15.117, 17.108] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_large | clean | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_large | degraded | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.172 [0.171, 0.174] | 0.000 [0.000, 0.000] | 32.283 [32.096, 32.377] | 0.367 [0.360, 0.382] | 1.083 [1.000, 1.250] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_large | nominal | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.172 [0.171, 0.174] | 0.000 [0.000, 0.000] | 32.283 [32.096, 32.377] | 0.367 [0.360, 0.382] | 1.083 [1.000, 1.250] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.428 [2.410, 2.437] | 2.242 [2.200, 2.275] | 2.782 [2.772, 2.801] | 17.114 [16.893, 17.289] | 0.000 [0.000, 0.000] | 12.733 [12.683, 12.775] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.437 [2.391, 2.482] | 2.258 [2.133, 2.433] | 2.765 [2.719, 2.812] | 17.170 [16.642, 17.745] | 0.000 [0.000, 0.000] | 12.758 [12.592, 12.992] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.420 [2.375, 2.455] | 2.200 [2.133, 2.258] | 2.793 [2.754, 2.843] | 16.938 [16.534, 17.285] | 0.000 [0.000, 0.000] | 12.683 [12.600, 12.750] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_small | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.124 [2.124, 2.124] | 2.600 [2.600, 2.600] | 3.149 [3.149, 3.149] | 16.527 [16.527, 16.527] | 0.000 [0.000, 0.000] | 13.400 [13.400, 13.400] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_small | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.125 [2.066, 2.185] | 2.600 [2.492, 2.708] | 3.155 [3.074, 3.236] | 16.568 [16.030, 17.114] | 0.000 [0.000, 0.000] | 13.417 [13.308, 13.525] | 0.000 [0.000, 0.000] |
| plausibility | spoof_longitudinal_small | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.124 [2.091, 2.158] | 2.617 [2.575, 2.667] | 3.150 [3.104, 3.197] | 16.569 [16.283, 16.869] | 0.000 [0.000, 0.000] | 13.442 [13.400, 13.500] | 0.000 [0.000, 0.000] |
| trajectory | benign | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.296 [2.203, 2.383] | 5.017 [4.242, 5.783] | 3.240 [3.216, 3.268] | 20.516 [18.936, 22.020] | 0.750 [0.500, 1.000] | 16.025 [15.242, 16.792] | 0.000 [0.000, 0.000] |
| trajectory | benign | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.301 [2.204, 2.378] | 4.967 [4.158, 5.709] | 3.245 [3.201, 3.298] | 20.518 [18.896, 21.903] | 0.750 [0.500, 1.000] | 15.950 [15.083, 16.742] | 0.000 [0.000, 0.000] |
| trajectory | benign | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.200 [2.105, 2.303] | 4.208 [3.425, 5.000] | 3.267 [3.241, 3.293] | 18.894 [17.294, 20.603] | 0.500 [0.250, 0.750] | 15.208 [14.400, 16.025] | 0.000 [0.000, 0.000] |
| trajectory | replay_long | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| trajectory | replay_long | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.031 [1.936, 2.155] | n/a | 3.347 [3.253, 3.445] | 16.202 [15.081, 17.871] | 0.083 [0.000, 0.250] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| trajectory | replay_long | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.000 [1.976, 2.024] | n/a | 3.334 [3.294, 3.373] | 15.649 [15.432, 15.865] | 0.000 [0.000, 0.000] | 30.000 [30.000, 30.000] | 1.000 [1.000, 1.000] |
| trajectory | replay_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_short | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| trajectory | replay_short | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.819 [1.699, 1.928] | 3.200 [2.967, 3.383] | 3.694 [3.468, 3.960] | 14.047 [12.991, 15.006] | 0.083 [0.000, 0.250] | 15.258 [15.008, 15.458] | 0.000 [0.000, 0.000] |
| trajectory | replay_short | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.470 [1.470, 1.470] | 2.100 [2.100, 2.100] | 4.495 [4.495, 4.495] | 10.440 [10.440, 10.440] | 2.000 [2.000, 2.000] | 14.000 [14.000, 14.000] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_large | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.740 [1.740, 1.740] | 2.217 [2.200, 2.242] | 3.807 [3.807, 3.807] | 13.339 [13.339, 13.339] | 0.000 [0.000, 0.000] | 13.233 [13.200, 13.283] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_large | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.720 [1.672, 1.764] | 2.358 [2.150, 2.642] | 3.881 [3.765, 4.000] | 13.396 [13.049, 13.740] | 0.167 [0.000, 0.417] | 13.425 [13.133, 13.808] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_large | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.740 [1.740, 1.740] | 2.175 [2.141, 2.217] | 3.807 [3.807, 3.807] | 13.332 [13.328, 13.336] | 0.000 [0.000, 0.000] | 13.192 [13.142, 13.258] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.740 [1.740, 1.740] | 2.208 [2.200, 2.225] | 3.807 [3.807, 3.807] | 13.339 [13.339, 13.339] | 0.000 [0.000, 0.000] | 13.217 [13.200, 13.250] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.832 [1.832, 1.832] | 2.350 [2.292, 2.400] | 3.621 [3.621, 3.621] | 14.134 [14.098, 14.157] | 0.000 [0.000, 0.000] | 13.333 [13.225, 13.417] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.740 [1.740, 1.740] | 2.183 [2.142, 2.225] | 3.807 [3.807, 3.807] | 13.334 [13.330, 13.338] | 0.000 [0.000, 0.000] | 13.200 [13.150, 13.258] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_small | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.062 [2.051, 2.073] | 5.267 [5.242, 5.292] | 3.656 [3.644, 3.669] | 18.478 [18.357, 18.599] | 1.000 [1.000, 1.000] | 16.475 [16.442, 16.508] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_small | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.057 [1.959, 2.156] | 4.325 [3.483, 5.100] | 3.510 [3.441, 3.571] | 17.806 [16.213, 19.274] | 0.667 [0.417, 0.917] | 15.408 [14.500, 16.234] | 0.000 [0.000, 0.000] |
| trajectory | spoof_lateral_small | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.047 [1.963, 2.131] | 4.383 [3.617, 5.142] | 3.546 [3.515, 3.578] | 17.712 [16.338, 19.086] | 0.667 [0.417, 0.917] | 15.475 [14.667, 16.275] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_large | clean | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_large | degraded | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_large | nominal | 0.000 [0.000, 0.000] | 1.000 [1.000, 1.000] | 0.171 [0.171, 0.171] | 0.000 [0.000, 0.000] | 32.377 [32.377, 32.377] | 0.360 [0.360, 0.360] | 1.000 [1.000, 1.000] | 12.500 [12.500, 12.500] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_medium | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.721 [1.712, 1.730] | 1.450 [1.425, 1.475] | 3.807 [3.807, 3.807] | 11.409 [11.324, 11.494] | 0.000 [0.000, 0.000] | 11.850 [11.825, 11.875] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_medium | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.437 [2.391, 2.482] | 2.258 [2.133, 2.433] | 2.765 [2.719, 2.812] | 17.170 [16.642, 17.745] | 0.000 [0.000, 0.000] | 12.758 [12.592, 12.992] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_medium | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 1.708 [1.687, 1.725] | 1.425 [1.383, 1.467] | 3.807 [3.807, 3.807] | 11.320 [11.172, 11.464] | 0.333 [0.000, 0.833] | 11.875 [11.833, 11.917] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_small | clean | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.356 [2.342, 2.370] | 5.450 [5.425, 5.475] | 3.331 [3.317, 3.345] | 21.663 [21.514, 21.811] | 1.000 [1.000, 1.000] | 16.450 [16.425, 16.475] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_small | degraded | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.125 [2.066, 2.185] | 2.600 [2.492, 2.708] | 3.155 [3.074, 3.236] | 16.568 [16.030, 17.114] | 0.000 [0.000, 0.000] | 13.417 [13.308, 13.525] | 0.000 [0.000, 0.000] |
| trajectory | spoof_longitudinal_small | nominal | 0.000 [0.000, 0.000] | 0.000 [0.000, 0.000] | 2.124 [2.091, 2.158] | 2.617 [2.575, 2.667] | 3.150 [3.104, 3.197] | 16.569 [16.283, 16.869] | 0.000 [0.000, 0.000] | 13.442 [13.400, 13.500] | 0.000 [0.000, 0.000] |


## Limitations

- These are surrogate safety measures in a simulator, not evidence of real-world crash risk, and no universal safety threshold should be inferred from them.
- One intersection, one sender, two attack families. Results describe this scenario, not V2X misbehaviour detection in general.
- Thresholds are calibrated per disturbance level, which is the most favourable case for each detector; calibration mismatch is a separate follow-up ablation.
- The twin is a point-mass kinematic model. Swapping in the SUMO backend changes car-following and lateral dynamics and would require re-calibration.
- Collision counts come from footprint overlap in a two-vehicle scenario, so they measure this specific conflict geometry rather than a general crash rate.
- The fallback policy avoided every collision in this campaign, so collision rate carries no information here and the comparison rests on the distance-based criteria. A scenario with a shorter sight distance or a heavier vehicle would restore the collision signal and should be run before any claim about crash avoidance is made.
