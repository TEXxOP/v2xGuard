# V2X-Guard — week 1: the deterministic safety baseline

Implementation of Modules 1–3 and the experiment protocol from the major-project synopsis
*"V2X-Guard: A Guardrailed Agentic Framework for Safety-Aware Evaluation of V2X Misbehavior
Detection"* (UPES Dehradun). The synopsis plans sixteen weeks; this repository is week one of a
two-week compression, and it deliberately stops before the agent.

**No generative model participates in any decision reported here.** Every threshold is fitted
from benign data, every flag comes from a closed-form check, and every safety number comes from
a deterministic simulator. That is the point of building this layer first: the investigation
agent in week two has to be evaluated against something, and if a language model were already
in the loop there would be no way to attribute a change in driving outcomes to the agent rather
than to the model's sampling temperature.

---

## The question this code exists to answer

V2X misbehaviour detectors are almost always reported with classification metrics — precision,
recall, F1, AUROC. Those metrics measure whether a detector notices a lie. They do not measure
whether the vehicle drives more safely as a result, and the two are not the same thing. A
detector that correctly rejects a falsified message leaves the receiver with no information at
all, which is not obviously better than acting on a message that was only slightly wrong.

So the question is made computable rather than argued: run the same scenario, the same attack
and the same channel conditions past three detectors, rank them by F1, rank them again by a
downstream driving outcome, and count the conditions where the two rankings pick different
winners.

The answer, in this scenario, is that they disagree often and substantially — and in both
directions.

---

## What the campaign found

1080 evaluation runs: three detectors × ten attack levels × three disturbance levels × twelve
seeds, 159,043 CAM messages classified. Full numbers in
[`results/week1/report.md`](results/week1/report.md).

**The rankings disagree in 18 of 135 (condition, criterion) pairs, affecting 9 of 27
conditions. 16 of those 18 survive a paired per-seed confidence interval that excludes zero**;
the remaining two are within run-to-run noise and the report says so rather than counting them.

Three cases carry the finding, all at the nominal disturbance level:

| attack | detector | F1 | min gap | max DRAC | missed warnings |
| --- | --- | --- | --- | --- | --- |
| `spoof_longitudinal_large` | plausibility | 0.018 | 0.37 m | 32.3 m/s² | 100% |
| | trajectory | 0.293 | 0.36 m | 32.4 m/s² | 100% |
| | combined | 0.294 | 0.37 m | 32.3 m/s² | 100% |
| `spoof_lateral_large` | plausibility | 0.976 | 10.22 m | 4.50 m/s² | 0% |
| | trajectory | 0.279 | 13.33 m | 3.81 m/s² | 0% |
| | combined | 0.976 | 10.22 m | 4.50 m/s² | 0% |
| `replay_short` | plausibility | 0.013 | 19.60 m | 3.24 m/s² | 0% |
| | trajectory | 1.000 | 10.44 m | 4.50 m/s² | 0% |
| | combined | 1.000 | 10.44 m | 4.50 m/s² | 0% |

The longitudinal spoof is the dangerous one: it leaves a 0.36 m gap and demands 32 m/s² of
deceleration — roughly three times what a road tyre can deliver — and every detector misses
every warning. It is also the hardest to detect, because a longitudinal offset keeps the
reported position on the carriageway and keeps the reported kinematics self-consistent; it
violates nothing except the truth about arrival time. `combined` scores sixteen times the F1 of
`plausibility` here and buys exactly zero safety.

The lateral spoof is the mirror image. It is trivially detectable, because it puts the sender
off the road, and it barely matters, because it hardly changes when the sender reaches the
junction. The two detectors that catch it end up with 3.1 m *less* clearance than the detector
that is fooled by it, because rejecting the message throws away arrival-time information that
was nearly correct and leaves the ego blind until its own sensors clear the corner.

`replay_short` is the sharpest version of the same effect: perfect detection (F1 1.000) drives
**9.2 m worse** than near-total blindness to the attack (F1 0.013). A short replay is stale by
so little that acting on it is close to acting on the truth, so a detector that rejects it pays
the full cost of having no data and receives almost no benefit.

Read together, detectability and severity are close to inversely ordered in this scenario. Every
attack some detector reliably caught (best F1 0.94–1.00) left at least 10.2 m of clearance and
produced no missed warnings; the one attack that was genuinely dangerous had a best F1 of 0.29.
All figures in this section are cell means at the nominal disturbance level.

### What the campaign did *not* find

No run collided — 0 of 1080. The assured-clear-distance fallback stopped the ego short every
time, so **collision rate carries no information in this campaign** and every claim above rests
on the distance- and deceleration-based measures instead. The report states this in a sentence
rather than printing a table of zeros, and the limitations section says what would have to
change (shorter sight distance, heavier vehicle) before crash avoidance could be claimed at all.

The held-out benign false-positive rate confirms the calibration was not achieved by cheating:
across the seeds no threshold ever saw, the worst pooled rate is 0.00176 (`combined`, degraded)
against a 0.010 budget, the worst single run is 0.00685, and **not one of the 108 benign runs
exceeded the budget**. The union detector's rate also comes out at almost exactly the sum of its
components' (0.00059 + 0.00117 = 0.00176), which independently validates the Bonferroni split.

---

## Running it

The package lives in `src/`, so `PYTHONPATH=src` is required rather than optional.

```bash
pip install -r requirements.txt

# 391 tests, about two seconds
PYTHONPATH=src python3 -m unittest discover -s tests -t .

# full campaign, ~95 s -> results/week1/{report.md,runs.jsonl,aggregate.json,events/,manifests/}
PYTHONPATH=src python3 -m v2xguard.cli run --config configs/week1.yaml

# a few seconds; exercises the protocol, measures nothing
PYTHONPATH=src python3 -m v2xguard.cli run --config configs/smoke.yaml

# narrate one run: what was flagged, what was gated, what the vehicle then did
PYTHONPATH=src python3 -m v2xguard.cli demo --attack spoof_longitudinal_large

# re-hash every retained event log against its manifest
PYTHONPATH=src python3 -m v2xguard.cli verify results/week1
```

Or all four stages at once, which is the recommended way to check a change:

```bash
bash scripts/reproduce_week1.sh
```

That script runs the tests, executes the campaign, verifies the evidence digests, and then
fails loudly unless the design hash recomputed from the frozen manifest equals
`df307e0dac9e…` and the held-out benign FPR is inside budget. Roughly two and a half minutes.

---

## Layout

| path | synopsis module | what it does |
| --- | --- | --- |
| `src/v2xguard/sim/` | Module 1 | Blind-intersection scenario behind a `SimulatorBackend` interface: a deterministic point-mass backend (`kinematic.py`) and a SUMO/TraCI backend of identical API (`sumo_backend.py`), plus road geometry and sight modelling. |
| `src/v2xguard/msglab/` | Module 2 | CAM generation at 10 Hz with GNSS/speed/heading noise, a lossy and latent channel, the attack catalogue (position spoofing split into lateral and longitudinal, plus replay), and the append-only evidence store. |
| `src/v2xguard/detect/` | Module 3 | Kinematic/map plausibility, constant-velocity trajectory residual with freshness and sequence checks, their union, and benign-only threshold calibration. |
| `src/v2xguard/safety/` | — | The deterministic response policy and the surrogate safety measures: TTC, PET, DRAC, minimum gap, hard-braking episodes, missed warnings, censored clearance time. |
| `src/v2xguard/experiment/` | — | Pre-registration and manifest hashing, the single-run engine, the campaign, bootstrap aggregation with paired per-seed differences, and report generation. |
| `configs/` | — | The pre-registered design as a diffable file. |
| `results/week1/` | — | The committed campaign: report, per-run summaries, calibration, and the retained evidence subset with SHA-256 digests. |

Two design decisions in there are worth flagging because they were mistakes first.

**Detection is separated from response.** An earlier version let a detector's verdict make the
receiver permanently distrust a sender, which turned a single transient false positive into a
vehicle that never trusted anything again. Detection now annotates; the policy decides, with
latching and hysteresis so that controller chatter cannot manufacture hard-braking events.

**Undefined is not zero.** Recall on a benign run, PET when only one vehicle entered the
conflict area, detection latency for an attack that was never detected, clearance time for a
run that never cleared — all of these are `n/a` in the output and none of them are imputed. An
earlier version reported an infinite DRAC as a finite number by evaluating it three times and
keeping the last, and reported gridlock as a missing clear time rather than as gridlock.

---

## Why the protocol is shaped the way it is

Evaluation seeds are split off and the manifest is frozen and hashed *before* calibration runs,
so no threshold can be fitted on a seed it is later scored on. The fitted thresholds are then
recorded as an amendment that provably does not alter the pre-registered design hash — there is
a test for exactly that, because an amendment that silently changed the hash would make
pre-registration decorative.

Thresholds are calibrated per disturbance level, which is the most charitable possible setting
for each detector: every one faces exactly the conditions it was tuned for, so any weakness the
study reports is intrinsic rather than an artefact of calibration mismatch. Deliberately
mismatching the two is a documented follow-up, not something baked in quietly.

The per-component false-positive budget is `target_fpr / 3` with a 1.25 safety factor, because
the `combined` detector is a union of three checks and a union's error rate accumulates. The
held-out numbers above show this held.

Comparisons are paired per seed. For a given seed every detector sees the same scenario, the
same attack and the same channel realisation, so the per-seed difference cancels scenario
variance that would otherwise swamp a three-metre effect. Confidence intervals are percentile
bootstrap resampled over runs. Ties are handled by reporting every detector tied for best and
recording a disagreement only when the two tied-for-best sets are disjoint — without that, which
detector the study called "safest" would have been decided by Python's dictionary iteration
order.

Every retained event log is append-only JSONL with a SHA-256 digest in its manifest, and
`cli verify` re-hashes all of them. Full logs are kept for one seed per cell: keeping all 1080
would cost about 100 MB and add no analytical value, since metrics are computed from every run
regardless.

Reproducibility was checked rather than assumed. Three independent full executions of the
campaign produced a **byte-identical `runs.jsonl`** (SHA-256 `4549792fdb82d6d6…`); the only
differences anywhere in the output tree were wall-clock timestamps and the output path itself.

---

## What is deliberately not here

The agent layer — retrieval over the standards and threat corpus, the guardrail chain, tool-use
for evidence lookup, and the LLM backend behind a pluggable interface — is week two. The
interface seam exists (`SimulatorBackend` is the model for it) but nothing calls a model, and
none of the numbers in this repository depend on one.

SUMO is not installed and cannot be reached from the environment this was built in, so
`sumo_backend.py` is written against the same interface, imports `traci` lazily, and is
untouched by any reported result. The two backends are not interchangeable: car-following and
lateral dynamics differ, so thresholds would need re-calibration before any cross-backend
comparison meant anything.

---

## Limitations worth stating plainly

These are surrogate safety measures in a simulator, not evidence of real-world crash risk, and
no universal safety threshold should be read off them. It is one intersection, one sender, two
attack families, and a point-mass vehicle model; the results describe this scenario rather than
V2X misbehaviour detection in general. Collision counts come from footprint overlap in a
two-vehicle conflict, and as noted, no run collided at all — so the comparison rests entirely
on distance and deceleration. The `combined` detector is a plain union, which is the simplest
possible fusion and not a strong baseline for fusion as such.

None of that weakens the central observation, which does not depend on the absolute numbers:
ranking misbehaviour detectors by classification quality selects a different winner than ranking
them by driving outcome, often enough and by large enough margins that reporting F1 alone is not
sufficient evidence that a detector makes a vehicle safer.
